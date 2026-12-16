# Track 05 · Files, Storage & Binary Ghosts

Deletion in databases and documents is usually logical rather than physical, and hiding secrets inside compiled native binaries still hands both the ciphertext and the decryption key to the client.

---

## Labs in This Track

### `01-file-and-sqlite-ghosts/` — SQLite Freelist/WAL & File Metadata Carving (`Planned`)
- **The Myth:** Deleting rows in SQLite, cropping a JPEG, or removing slides/sheets from an office document leaves nothing behind.
- **Technical Attack Mechanics:**
  - *SQLite:* `DELETE` marks B-tree slots and pages as free without zeroing payload bytes, and Write-Ahead Logs (`-wal`) retain historical frames until checkpointed and truncated.
  - *Images & OOXML:* Cameras and editors frequently leave the uncropped original image inside JPEG EXIF thumbnails (`APP1`), while `.docx`/`.pptx`/`.xlsx` zip containers often preserve embedded chart workbooks, uncropped media, and revision history.
- **Planned Synthetic Demo:** A "Digital Ghost Hunter" script that generates synthetic SQLite chat databases and edited JPEG/OOXML files, runs standard deletions/crops, and carves back the supposedly deleted content.
- **How We Evolve:** Enable `PRAGMA secure_delete = ON` + `VACUUM` for sensitive SQLite databases, strip EXIF/metadata on export, and re-encode/sanitize images and documents before distribution.

---

### `02-native-binary-secrets/` — Automated Secret Extraction from Stripped Native Binaries (`Planned`)
- **The Myth:** Moving an API key, signing secret, or proprietary check into a stripped, obfuscated native `.so`/ELF binary keeps it safe.
- **Technical Attack Mechanics:** Client-side binaries must ultimately decode or assemble their secrets in memory to use them. Static symbolic/concrete emulation (`Unicorn`, `angr`) or lightweight runtime hooking (`Frida`, `GDB`) intercepts the decoded secret directly from registers or heap/stack buffers regardless of symbol stripping or stack-string/XOR obfuscation.
- **Planned Synthetic Demo:** Compile a stripped C/C++ sample binary embedding a synthetic dummy key via stack-strings + multi-layer XOR obfuscation, then auto-extract the secret via Unicorn emulation and Frida hooking.
- **How We Evolve:** Never ship static secrets inside untrusted client binaries — broker access via short-lived, server-minted tokens paired with hardware/app attestation.
