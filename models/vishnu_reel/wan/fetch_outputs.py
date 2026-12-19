"""Pull outputs.bin (base64 in the run log), open it with the output key, extract. Usage: fetch_outputs.py RUN_LOG OUT_DIR"""
import base64, io, re, sys, tarfile
sys.path.insert(0, "/home/claude/open-blend-eye/tools/kaggle")
import seal
lines = open(sys.argv[1], errors="replace").read().splitlines()
grab, chunks = False, []
for l in lines:
    body = re.sub(r"^\S+Z ", "", l)
    if body.startswith("----- BASE64 outputs.bin"):
        grab, chunks = True, []
        continue
    if body.startswith("----- END outputs.bin"):
        grab = False
        continue
    if grab:
        chunks.append(body.strip())
blob = base64.b64decode("".join(chunks))
data = seal.open_sealed(blob, open("/mnt/project-files/series/kaggle/.output-key.hex").read().strip())
tarfile.open(fileobj=io.BytesIO(data)).extractall(sys.argv[2], filter="data")
print("ok", len(blob))
