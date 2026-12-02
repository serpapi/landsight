import json

import anthropic
import httpx2
import pytest

from landsight.grade import GradeError, Grader, SCHEMA

CV = "Backend engineer, 2016 to now. Built payment services in Go and Python on AWS."
POSTING = "We need 5+ years of Go. Experience with Kafka is a plus. Must be authorized to work in the US."
JOB = {"id": "j1", "title": "Senior Backend Engineer", "company": "Acme", "location": "Austin, TX", "description": POSTING}
WISHES = [{"id": "w1", "text": "Go on the backend", "kind": "want"}]
ANSWER = {
    "asks": [{"posting_quote": "We need 5+ years of Go", "ask": "Go", "must": True, "cv_quote": "in Go and Python", "met": "yes"},
             {"posting_quote": "Experience with Kafka is a plus", "ask": "Kafka", "must": False, "cv_quote": None, "met": "no"}],
    "gates": [{"quote": "Must be authorized to work in the US", "kind": "authorization", "demand": "US work authorization", "fits": "yes"}],
    "level": {"posting_quote": "Senior", "posting": "senior", "candidate": "senior"},
    "wishes": [{"id": "w1", "quote": "We need 5+ years of Go", "answer": "yes"}],
}


def grader(reply, sent):
    def handle(request):
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=reply(sent[-1]))
    g = Grader({"provider": "anthropic", "anthropic_key": "test", "anthropic_model": "claude-sonnet-5-5"})
    g.client = anthropic.Anthropic(api_key="test", http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handle)))
    return g


def message(body, stop="end_turn"):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5", "stop_reason": stop, "stop_sequence": None,
            "content": [{"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": json.dumps(body)}],
            "usage": {"input_tokens": 10, "output_tokens": 10}}


def reply(req):
    schema = req["output_config"]["format"]["schema"]
    if "asks" in schema["properties"]:
        return message(ANSWER)
    if "options" in schema["properties"]:
        return message({"options": ["Go"], "qualifiers": [], "why": "names Go", "verdict": "shows_it"})
    return message({"why": "says US only", "verdict": "does_not"})


def test_anthropic_request_and_grade():
    sent = []
    g = grader(reply, sent)
    out = g.grade(JOB, CV, WISHES, {"authorized": "US"})
    first = sent[0]
    assert first["model"] == "claude-sonnet-5-5"
    assert first["output_config"] == {"format": {"type": "json_schema", "schema": json.loads(json.dumps(SCHEMA))}, "effort": "low"}
    head, posting = first["messages"][0]["content"]
    assert head["cache_control"] == {"type": "ephemeral"} and "<cv>" in head["text"] and "<posting>" in posting["text"]
    assert [a["ask"] for a in out["asks"]] == ["Go", "Kafka"]
    assert out["wishes"]["w1"]["answer"] == "yes"
    assert out["eligible"] and out["model"] == "claude-sonnet-5-5"


def test_anthropic_refusal_is_a_grade_error():
    g = grader(lambda req: message({}, stop="refusal"), [])
    with pytest.raises(GradeError):
        g.grade(JOB, CV, WISHES)
