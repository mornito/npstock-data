# Reconstructing the data files

The connector used to push this repository accepts UTF-8 text only, so each
`data/*.csv.gz` file is stored base64-encoded and split into parts under
`data-b64/` (`<name>.csv.gz.b64.001`, `.002`, ...).

To rebuild byte-identical `.csv.gz` files:

```bash
python3 scripts/reconstruct_data.py
sha256sum -c SHA256SUMS   # paths are data/<name>.csv.gz
```

`reconstruct_data.py` verifies size and SHA-256 of every file against
`data-b64/INDEX.txt` before writing it to `data/`.
