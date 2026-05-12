"""Tests for the Dataverse $batch response parser."""
from __future__ import annotations

from src.dataverse_client import _parse_batch_response


SUCCESS_BATCH = """--batchresponse_xxx
Content-Type: multipart/mixed; boundary=changesetresponse_yyy

--changesetresponse_yyy
Content-Type: application/http
Content-Transfer-Encoding: binary
Content-ID: 1

HTTP/1.1 204 No Content
OData-Version: 4.0

--changesetresponse_yyy
Content-Type: application/http
Content-Transfer-Encoding: binary
Content-ID: 2

HTTP/1.1 204 No Content
OData-Version: 4.0

--changesetresponse_yyy--
--batchresponse_xxx--
"""


def test_parses_two_successes():
    result = _parse_batch_response(SUCCESS_BATCH, expected_count=2)
    assert result["created"] == 2
    assert result["errors"] == []


def test_201_also_counts_as_created():
    text = SUCCESS_BATCH.replace("204 No Content", "201 Created")
    result = _parse_batch_response(text, expected_count=2)
    assert result["created"] == 2
    assert result["errors"] == []


MIXED_BATCH = """--batchresponse_xxx
Content-Type: multipart/mixed; boundary=changesetresponse_yyy

--changesetresponse_yyy
Content-Type: application/http
Content-Transfer-Encoding: binary
Content-ID: 1

HTTP/1.1 204 No Content

--changesetresponse_yyy
Content-Type: application/http
Content-Transfer-Encoding: binary
Content-ID: 2

HTTP/1.1 400 Bad Request
Content-Type: application/json

{"error":{"code":"0x0","message":"Required field missing"}}

--changesetresponse_yyy--
--batchresponse_xxx--
"""


def test_mixed_response_counts_errors_separately():
    result = _parse_batch_response(MIXED_BATCH, expected_count=2)
    assert result["created"] == 1
    assert len(result["errors"]) == 1
    err = result["errors"][0]
    assert err["index"] == 1
    assert err["status"] == 400


def test_missing_content_id_is_reported_as_error_not_success():
    # This is the original bug: missing Content-ID used to count as +1 created.
    incomplete = """--batchresponse_xxx
Content-Type: multipart/mixed; boundary=cs

--cs
Content-Type: application/http
Content-ID: 1

HTTP/1.1 204 No Content

--cs--
"""
    result = _parse_batch_response(incomplete, expected_count=3)
    assert result["created"] == 1
    assert len(result["errors"]) == 2
    assert all(e["status"] == "missing" for e in result["errors"])
