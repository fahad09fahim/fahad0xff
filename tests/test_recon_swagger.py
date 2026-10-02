"""Tests for Swagger/OpenAPI discovery classification and spec parsing."""

from fahad0xfinder.recon.swagger import classify, is_spec_kind, parse_spec_paths

OPENAPI_JSON = '{"openapi":"3.0.0","info":{"title":"API","version":"1"},"paths":{"/users":{"get":{}},"/users/{id}":{"get":{}}}}'
SWAGGER_JSON = '{"swagger":"2.0","paths":{"/a":{}}}'
OPENAPI_YAML = "openapi: 3.0.0\ninfo:\n  title: API\n  version: '1'\npaths:\n  /users:\n    get: {}\n"
SWAGGER_UI = '<html><head></head><body><div id="swagger-ui"></div><script src="swagger-ui-bundle.js"></script></body></html>'
REDOC = '<html><body><redoc spec-url="/openapi.json"></redoc></body></html>'
LOGIN = '<html><body><form action="/login" method="post"><input type="password" name="p"></form></body></html>'


def test_classify_openapi_json():
    assert classify(OPENAPI_JSON, "application/json", "https://example.com/openapi.json") == "openapi-json"
    assert is_spec_kind("openapi-json")


def test_classify_swagger_json():
    assert classify(SWAGGER_JSON, "application/json", "https://example.com/swagger.json") == "swagger-json"


def test_classify_openapi_yaml():
    assert classify(OPENAPI_YAML, "application/yaml", "https://example.com/openapi.yaml") == "openapi-yaml"


def test_classify_swagger_ui_and_redoc():
    assert classify(SWAGGER_UI, "text/html", "https://example.com/swagger-ui.html") == "swagger-ui"
    assert classify(REDOC, "text/html", "https://example.com/redoc") == "redoc"


def test_login_page_is_not_a_spec():
    assert classify(LOGIN, "text/html", "https://example.com/login") == ""


def test_parse_spec_paths_json_and_yaml():
    assert parse_spec_paths(OPENAPI_JSON, "openapi-json") == ["/users", "/users/{id}"]
    assert parse_spec_paths(OPENAPI_YAML, "openapi-yaml") == ["/users"]


def test_parse_spec_paths_ignores_html():
    assert parse_spec_paths(LOGIN, "openapi-json") == []
