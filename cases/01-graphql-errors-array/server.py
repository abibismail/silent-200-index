# GraphQL over HTTP: errors travel in the body, the status stays 200.
import json
import re
from mock import serve

product = {"id": "gid://shopify/Product/1", "title": "Classic Tee"}


def route(method, path, headers, body):
    if method == "POST" and path == "/admin/api/graphql.json":
        query = json.loads(body)["query"].strip()
        if query.startswith("mutation"):
            if headers.get("X-Shopify-Access-Token") == "has-write-products":
                product["title"] = re.search(r'title: "([^"]*)"', query).group(1)
                return 200, {"data": {"productUpdate": {"product": {"title": product["title"]}, "userErrors": []}}}
            # Token lacks write scope. Nothing is written; the HTTP layer still says 200.
            return 200, {
                "data": {"productUpdate": None},
                "errors": [{
                    "message": "Access denied for productUpdate field. Required access: `write_products` access scope.",
                    "extensions": {"code": "ACCESS_DENIED"},
                    "path": ["productUpdate"],
                }],
            }
        return 200, {"data": {"product": dict(product)}}
    return 404, {"error": "not found"}


serve(route)
