import json

with open("gtfs_export/web_data.json", encoding="utf-8") as f:
    data_json = f.read()

with open("page_head.html", encoding="utf-8") as f:
    head = f.read()
with open("page_body.html", encoding="utf-8") as f:
    body = f.read()
with open("page_script.js", encoding="utf-8") as f:
    script = f.read()

html = (
    head + "\n" + body + "\n"
    "<script>\nconst DATA = " + data_json + ";\n</script>\n"
    "<script>\n" + script + "\n</script>\n"
)

with open("reseau_stm.html", "w", encoding="utf-8") as f:
    f.write(html)

with open("DATA_INLINE.js", "w", encoding="utf-8") as f:
    f.write("const DATA = " + data_json + ";\n")

print(f"✅ reseau_stm.html — {len(html)/1024:.0f} Ko")
