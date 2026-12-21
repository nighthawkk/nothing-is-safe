# Nothing Is Safe: We Need to Evolve

[![arXiv](https://img.shields.io/badge/arXiv-2612.30426-b31b1b.svg)](https://arxiv.org/abs/2612.30426)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25390185.svg)](https://doi.org/10.5281/zenodo.25390185)

Most real-world security and privacy failures stem from broken mental models rather than exotic zero-days. Teams routinely treat lossy-looking transforms, naive redaction, weak randomness, side-channel-leaky encryption, or client-side obfuscation as cryptographic erasure.

This repository collects reproducible, self-contained PoC labs showing why widely trusted "irreversible & safe" assumptions fail in practice, paired with the concrete engineering fixes required to evolve past them.

> **Synthetic-data-only:** Every lab generates and attacks its own local, synthetic test fixtures. See [SECURITY.md](./SECURITY.md) for scope and responsible research guidelines.

---

## Lab Matrix (5 Tracks · 14 Labs)

> **Track 01 is Live:** Read on [arXiv (`2612.30426`)](https://arxiv.org/abs/2612.30426), [Zenodo (`10.5281/zenodo.25390185`)](https://doi.org/10.5281/zenodo.25390185), [SSRN (`7837598`)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7837598), or [0xNIGHTHAWK](https://nighthawkk.github.io/posts/the-illusion-of-visual-erasure/) ([Camera-Ready PDF](https://nighthawkk.github.io/nothing-is-safe/paper.pdf) · [Anonymous CFP Draft](./01-visual-redaction/paper/paper_anonymous.pdf)), inspect the [Real-World Tool, OSS & Live Device/Chat Audit](./01-visual-redaction/04-realworld-ecosystem-audit), run [`redaction_audit.py`](./01-visual-redaction/auditor/redaction_audit.py), or launch the [Live Interactive Workbench](https://nighthawkk.github.io/nothing-is-safe/).

| Track | Lab | The Myth | Why It Breaks | The Evolution (Real Fix) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **01 · Visual & Document Redaction** | [`01-blur-pixelation-swirl`](./01-visual-redaction/01-blur-pixelation-swirl) | Blur, pixelation, and swirl filters destroy text and faces. | Linear blur is invertible convolution (Wiener / Richardson–Lucy deconvolution + linear beam); mosaic pixelation yields to grid detection & block matching; swirl is a bijective warp. | Replace pixels with flat uniform color (or independent noise) over a padded bounding box; never apply filters to sensitive regions. | `Live` |
| **01 · Visual & Document Redaction** | [`02-blackbox-pdf-highlighter`](./01-visual-redaction/02-blackbox-pdf-highlighter) | Flattened black boxes and highlighter strokes hide text safely. | PDF overlays often keep the underlying text stream; `<100%` alpha highlighters survive contrast stretching; flattened black boxes leak proportional-font width and kerning. | Strip underlying PDF objects with true redaction tools and use fixed-width / full-line bars that hide string length. | `Live` |
| **01 · Visual & Document Redaction** | [`03-acropalypse-png-crop`](./01-visual-redaction/03-acropalypse-png-crop) | Cropping a screenshot permanently deletes the cropped region. | In-place truncation bugs (*aCropalypse*, CVE-2023-21036) leave trailing `IDAT`/DEFLATE bytes past `IEND`, allowing bitstream resynchronization of the cropped area. | Write cropped images to fresh buffers/files and strip trailing bytes after format EOF markers. | `Live` |
| **02 · Crypto, Hashing & Traffic** | [`01-pii-hash-reversal`](./02-crypto-and-traffic/01-pii-hash-reversal) | SHA-256 hashing phones, emails, or IPv4s anonymizes datasets. | Cryptographic one-wayness does not fix low-entropy input spaces; full IPv4 or regional phone/DOB ranges enumerate rapidly. | Use keyed MACs (`HMAC` with an HSM-held secret) or vault tokenization instead of raw hashing for PII. | `Planned` |
| **02 · Crypto, Hashing & Traffic** | [`02-prng-state-recovery`](./02-crypto-and-traffic/02-prng-state-recovery) | `random` / `Math.random()` is unpredictable enough for tokens and IDs. | Standard PRNGs are invertible state machines: 624 outputs clone Python `MT19937`; ~3–5 V8 `Math.random()` doubles let Z3 solve `xorshift128+`. | Always use CSPRNGs (`secrets`, `crypto.randomBytes`, `getrandom()`). | `Planned` |
| **02 · Crypto, Hashing & Traffic** | [`03-tls-length-sidechannels`](./02-crypto-and-traffic/03-tls-length-sidechannels) | TLS/HTTPS hides everything sent and received on the wire. | Encryption hides content, not length or timing, enabling BREACH compression oracles and streamed LLM token-length inference. | Disable HTTP compression on secret-bearing responses; pad or batch streamed frames where sensitive. | `Planned` |
| **02 · Crypto, Hashing & Traffic** | [`04-timing-oracle`](./02-crypto-and-traffic/04-timing-oracle) | String `==` on secrets/HMACs is safe if the secret is long. | Early-exit comparison leaks matching prefix length via nanosecond/microsecond latency distributions, recovering secrets byte-by-byte. | Use constant-time comparison (`hmac.compare_digest`, `CRYPTO_memcmp`). | `Planned` |
| **03 · AI & Data "Anonymization"** | [`01-embedding-inversion`](./03-ai-and-anonymization/01-embedding-inversion) | Storing vector embeddings instead of raw text protects privacy. | Dense embeddings preserve lexical and semantic geometry; iterative inversion (Vec2Text-style) reconstructs readable text and PII. | Apply the same ACLs and encryption to vector DBs as raw text; use differential privacy or lossy task-specific quantization if sharing. | `Planned` |
| **03 · AI & Data "Anonymization"** | [`02-dataset-deanonymization`](./03-ai-and-anonymization/02-dataset-deanonymization) | Stripping names and IDs from location/tabular data anonymizes users. | High-dimensional human behavior is a fingerprint: 4 coarse spatiotemporal pings or basic quasi-identifiers collapse uniqueness rapidly. | Enforce differential privacy, aggregation thresholds, and strict retention minimization. | `Planned` |
| **04 · Audio, Video & Side-Channels** | [`01-voice-mask-inversion`](./04-audio-video-sidechannels/01-voice-mask-inversion) | Pitch-shifting a voice anonymizes the speaker. | Naive pitch/formant shifts are near-invertible transforms, and speaker cadence/prosody remains intact. | Use neural voice conversion (resynthesis from text/phonemes into a synthetic voice) or text-only transcripts. | `Planned` |
| **04 · Audio, Video & Side-Channels** | [`02-acoustic-keystrokes`](./04-audio-video-sidechannels/02-acoustic-keystrokes) | Room microphone audio cannot reveal what you are typing. | Per-key chassis resonance plus digraph timing enables spectrogram classification and HMM text decoding. | Prefer hardware-backed passkeys/biometrics over typed secrets, and enforce push-to-talk / hardware mute. | `Planned` |
| **04 · Audio, Video & Side-Channels** | [`03-visual-microphone`](./04-audio-video-sidechannels/03-visual-microphone) | A silent video contains no audio information. | Acoustic waves induce sub-pixel vibrations in lightweight objects; phase extraction or rolling-shutter skew recovers tones/speech. | Apply physical/acoustic controls and camera placement discipline in sensitive spaces. | `Planned` |
| **05 · Files, Storage & Binaries** | [`01-file-and-sqlite-ghosts`](./05-files-and-binaries/01-file-and-sqlite-ghosts) | Deleted SQLite rows and edited docs/images leave nothing behind. | SQLite `DELETE` leaves rows in freelist pages and WAL journals; JPEGs keep uncropped EXIF thumbnails; OOXML keeps revision/source artifacts. | Enable `PRAGMA secure_delete = ON` + `VACUUM`, scrub metadata, and re-encode media before sharing. | `Planned` |
| **05 · Files, Storage & Binaries** | [`02-native-binary-secrets`](./05-files-and-binaries/02-native-binary-secrets) | Moving secrets into a stripped/obfuscated native binary keeps them safe. | Client code must decode secrets to use them; static emulation (Unicorn/angr) or runtime hooking dumps keys straight from memory/registers. | Never ship static secrets to untrusted clients; broker short-lived server-minted tokens with attestation. | `Planned` |

---

## Repository Layout

```text
nothing-is-safe/
├── 01-visual-redaction/
│   ├── README.md
│   ├── 01-blur-pixelation-swirl/
│   ├── 02-blackbox-pdf-highlighter/
│   ├── 03-acropalypse-png-crop/
│   └── 04-realworld-ecosystem-audit/
├── 02-crypto-and-traffic/
│   ├── README.md
│   ├── 01-pii-hash-reversal/
│   ├── 02-prng-state-recovery/
│   ├── 03-tls-length-sidechannels/
│   └── 04-timing-oracle/
├── 03-ai-and-anonymization/
│   ├── README.md
│   ├── 01-embedding-inversion/
│   └── 02-dataset-deanonymization/
├── 04-audio-video-sidechannels/
│   ├── README.md
│   ├── 01-voice-mask-inversion/
│   ├── 02-acoustic-keystrokes/
│   └── 03-visual-microphone/
├── 05-files-and-binaries/
│   ├── README.md
│   ├── 01-file-and-sqlite-ghosts/
│   └── 02-native-binary-secrets/
├── LICENSE
├── README.md
└── SECURITY.md
```

---

## Responsible Research & Ethics

This project exists strictly for security education, defensive engineering, and awareness.
- All proofs-of-concept operate exclusively on locally generated synthetic fixtures (dummy credentials, generated images/audio, synthetic datasets, self-compiled sample binaries).
- No live targets, third-party leaked datasets, or unredacted user data are included or targeted.
- Every broken assumption is paired with a concrete, practical remediation ("How We Evolve").

## Author

Independent personal research by Aman Kumar ([@nighthawkk](https://github.com/nighthawkk) · [0xNIGHTHAWK](https://nighthawkk.github.io)).
Licensed under the [MIT License](./LICENSE).
