# Track 04 · Audio, Video & Physical Side-Channels

Physical signals bleed across modalities in ways people rarely model: voice disguises preserve vocal-tract invariants, keyboards broadcast acoustic fingerprints, and sound waves leave sub-pixel motion trails in silent video.

---

## Labs in This Track

### `01-voice-mask-inversion/` — Pitch & Formant Voice-Mask Inversion (`Planned`)
- **The Myth:** Shifting the pitch of an audio clip anonymizes the speaker.
- **Technical Attack Mechanics:** Basic DSP pitch/formant shifts are parameterized, nearly invertible transforms. Sweeping F0/formant scaling ratios back toward natural vocal-tract geometry restores intelligible speech and speaker traits, while cadence and prosody remain untouched.
- **Planned Synthetic Demo:** Apply deterministic pitch/formant masking to a synthetic speech sample, automatically invert the shift parameters, and compare speaker-embedding similarity before and after inversion.
- **How We Evolve:** Use full neural voice conversion (extracting content/phonemes and resynthesizing in a separate synthetic speaker identity) or publish text-only transcripts.

---

### `02-acoustic-keystrokes/` — Acoustic Keystroke Inference (`Planned`)
- **The Myth:** Room microphone audio during a call cannot reveal what someone is typing.
- **Technical Attack Mechanics:** Every key has a distinct mechanical and chassis acoustic resonance depending on its physical position, and typists exhibit measurable inter-keystroke (digraph) timing patterns. Combining spectrogram classification with an HMM/n-gram language prior recovers typed sequences.
- **Planned Synthetic Demo:** Synthetic/self-recorded labeled keystroke audio corpus + spectrogram classifier paired with a Viterbi/HMM decoder recovering typed test strings.
- **How We Evolve:** Eliminate typed secrets with hardware-backed passkeys/biometrics, enforce push-to-talk or hardware mic muting, and consider acoustic masking where sensitive typing occurs on open mics.

---

### `03-visual-microphone/` — Audio Recovery from Silent Video (`Planned`)
- **The Myth:** A silent video stream carries zero audio information.
- **Technical Attack Mechanics:** Airborne sound pressure induces microscopic, sub-pixel vibrations in lightweight objects (water surfaces, foil, leaves, plastic bags). Complex steerable pyramid phase extraction — or rolling-shutter scanline skew analysis — recovers recognizable tones and speech signals (*The Visual Microphone*).
- **Planned Synthetic Demo:** Synthetic physically simulated video of a vibrating membrane driven by a known test tone/speech waveform, plus a phase-based signal extractor reconstructing a playable `.wav` file.
- **How We Evolve:** Account for line-of-sight visual vibration surfaces and optical paths in high-security physical threat models.
