GET {{base_url}}/health
HTTP 200
[Asserts]
jsonpath "$.status" == "ok"

GET {{base_url}}/ready
HTTP 200
[Asserts]
jsonpath "$.status" == "ok"
