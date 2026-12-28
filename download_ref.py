import urllib.request
import zipfile
import pathlib
import os

url = "https://cdn.discordapp.com/attachments/1021120023433056257/1551651348695613571/Rusted_Warfare__Unit_Modding_Reference_Q3_2026.zip?ex=6b3349ad&is=6b31f82d&hm=ca46364304e5240842fc1310b912154dab7c4e6c9592391d6cf4dcbc150b949d&"
target_dir = pathlib.Path("/tmp/rwide/modding_ref")
target_dir.mkdir(parents=True, exist_ok=True)
zip_path = target_dir / "ref.zip"

print("Downloading modding reference...")
try:
    urllib.request.urlretrieve(url, zip_path)
    with zipfile.ZipFile(zip_path, 'r') as z:
        z.extractall(target_dir)
    print("Extracted successfully!")
    for p in target_dir.rglob("*"):
        print(" -", p.relative_to(target_dir))
except Exception as e:
    print("Download/extract error:", e)
