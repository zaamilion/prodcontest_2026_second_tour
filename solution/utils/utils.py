def error_priority(error):
    field = error["field"]
    if "latitude" in field or "longitude" in field:
        return 0
    return 1
