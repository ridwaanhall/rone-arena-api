from app.main import app


def test_public_schema_describes_status_codes_and_collection_headers():
    spec = app.openapi()
    responses = spec["paths"]["/api/heroes/rank"]["get"]["responses"]
    assert {"200", "304", "401", "403", "404", "405", "422", "429", "500", "502", "503", "504"} <= responses.keys()
    assert "content" not in responses["304"]
    assert "X-Rone-Fetched-At" in responses["200"]["headers"]
    assert "X-Rone-Fetched-At" not in spec["paths"]["/api/user/info"]["get"]["responses"]["200"].get("headers", {})
    for status in ("422", "429", "502", "503", "504"):
        name = responses[status]["$ref"].split("/")[-1]
        error = spec["components"]["responses"][name]["content"]["application/json"]
        assert error["schema"]["$ref"] == "#/components/schemas/ArenaError"
        assert error["example"]["code"]
