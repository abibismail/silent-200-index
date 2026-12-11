def check(intent, write, before, after):
    assert write["exit_code"] == 0 and after["exists"], "tool failed or artifact missing"
    assert after["bytes"] > 0, "artifact is 0 bytes"  # passes: an empty gzip is still 20 bytes
    assert after["data_rows"] >= intent["min_rows"], f"artifact has {after['data_rows']} data rows ({after['bytes']} bytes, exit 0)"
