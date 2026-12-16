"""Build publication-grade two-column academic paper.pdf from results.json and figures."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

PAPER_DIR = Path(__file__).resolve().parent
TRACK_DIR = PAPER_DIR.parent
RESULTS_JSON = BENCH_DIR = TRACK_DIR / "benchmarks" / "results.json"
FIG_DIR = PAPER_DIR / "figures"
OUT_PDF = PAPER_DIR / "paper.pdf"


def _fig_b64(filename: str) -> str:
    data = (FIG_DIR / filename).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def build_html(res: dict) -> str:
    swirl_rows = "".join(
        f"<tr><td>{r['strength']:.1f}</td><td>{r['est_strength']:.3f}</td>"
        f"<td>{r['distorted_psnr']:.2f}</td><td>{r['exact_psnr']:.2f}</td>"
        f"<td><b>{r['blind_psnr']:.2f}</b></td><td>{r['blind_ssim']:.4f}</td></tr>"
        for r in res["swirl"]
    )
    blur_rows = "".join(
        f"<tr><td>{r['sigma']:.1f}</td><td>{r['mean_blurred_psnr']:.2f}</td>"
        f"<td>{r['mean_wiener_psnr']:.2f}</td><td>{r['mean_rl_psnr']:.2f}</td>"
        f"<td><b>{r['beam_char_acc']:.1f}%</b></td><td>{r['beam_exact_token_pct']:.0f}%</td></tr>"
        for r in res["gaussian_blur"]
    )
    pix_rows = "".join(
        f"<tr><td>{r['block_size']}×{r['block_size']}</td><td>{r['mean_pixelated_psnr']:.2f}</td>"
        f"<td>{r['grid_detect_pct']:.0f}%</td><td><b>{r['beam_char_acc']:.1f}%</b></td>"
        f"<td>{r['beam_exact_token_pct']:.0f}%</td></tr>"
        for r in res["pixelation"]
    )
    hl_rows = "".join(
        f"<tr><td>{r['alpha']*100:.1f}%</td><td>{r['delta_levels']}</td>"
        f"<td>{'Yes' if r['recoverable'] else 'No'}</td>"
        f"<td><b>{r['binary_accuracy_pct']:.1f}%</b></td></tr>"
        for r in res["highlighter"]
    )
    fw_rows = "".join(
        f"<tr><td>±{int(r['tolerance_px'])} px</td><td>{r['tight_median_matches']:.0f}</td>"
        f"<td>{r['tight_mean_matches']:.1f}</td><td><b>{r['tight_mean_reduction_pct']:.1f}%</b></td>"
        f"<td>{r['tight_mean_leaked_bits']:.2f} b</td><td>{r['safe_mean_matches']:.0f} (0.00 b)</td></tr>"
        for r in res["font_width"]["by_tolerance"]
    )
    acro_rows = "".join(
        f"<tr><td>{r['crop_ratio_pct']:.0f}% ({r['crop_height_px']} px)</td>"
        f"<td>{r['cropped_bytes']:,}</td><td>{r['trailing_bytes']:,}</td>"
        f"<td>{r['recovered_rows']}/480</td><td><b>{r['recovery_pct']:.1f}%</b></td>"
        f"<td>{r['bottom_mae']:.2f}</td></tr>" if r["bottom_mae"] is not None else
        f"<tr><td>{r['crop_ratio_pct']:.0f}% ({r['crop_height_px']} px)</td>"
        f"<td>{r['cropped_bytes']:,}</td><td>{r['trailing_bytes']:,}</td>"
        f"<td>0/480</td><td>0.0%</td><td>&mdash;</td></tr>"
        for r in res["acropalypse"]
    )

    f1 = _fig_b64("fig1_visual_showcase.png")
    f2 = _fig_b64("fig2_blur_pixel_curves.png")
    f3 = _fig_b64("fig3_highlighter_cliff.png")
    f4 = _fig_b64("fig4_font_width_entropy.png")
    f5 = _fig_b64("fig5_acropalypse_recovery.png")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<style>
  @page {{
    size: Letter;
    margin: 0.65in 0.60in 0.68in 0.60in;
  }}
  body {{
    font-family: "Liberation Serif", Georgia, serif;
    font-size: 9.4pt;
    line-height: 1.38;
    color: #111827;
    margin: 0;
  }}
  .header-block {{
    text-align: center;
    border-bottom: 1.5px solid #111827;
    padding-bottom: 10px;
    margin-bottom: 14px;
  }}
  h1.title {{
    font-family: "Liberation Serif", Georgia, serif;
    font-size: 16.5pt;
    line-height: 1.18;
    font-weight: 700;
    margin: 0 0 8px 0;
  }}
  .author {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 9.5pt;
    font-weight: 600;
    margin: 0;
  }}
  .affil {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 8.2pt;
    color: #4b5563;
    margin: 2px 0 8px 0;
  }}
  .abstract-box {{
    text-align: justify;
    background: #f8fafc;
    border: 0.8px solid #cbd5e1;
    padding: 8px 12px;
    font-size: 8.8pt;
    line-height: 1.35;
    margin-top: 6px;
  }}
  .keywords {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 8pt;
    margin-top: 5px;
    color: #374151;
    text-align: left;
  }}
  .two-col {{
    column-count: 2;
    column-gap: 0.24in;
    text-align: justify;
    hyphens: auto;
  }}
  h2 {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 10.3pt;
    font-weight: 700;
    color: #0f172a;
    border-bottom: 0.75px solid #cbd5e1;
    padding-bottom: 2px;
    margin: 12px 0 5px 0;
    break-after: avoid;
  }}
  h3 {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 9.2pt;
    font-weight: 700;
    color: #1e293b;
    margin: 8px 0 3px 0;
    break-after: avoid;
  }}
  p {{ margin: 0 0 6px 0; }}
  .math-block {{
    font-family: "Liberation Serif", Georgia, serif;
    font-style: italic;
    background: #f9fafb;
    border-left: 2px solid #334155;
    padding: 4px 8px;
    margin: 6px 0;
    font-size: 9pt;
    break-inside: avoid;
  }}
  code {{
    font-family: "DejaVu Sans Mono", monospace;
    font-size: 8pt;
    background: #f1f5f9;
    padding: 0 2px;
  }}
  .span-all {{
    column-span: all;
    margin: 10px 0;
    break-inside: avoid;
  }}
  .fig-box {{
    margin: 8px 0;
    break-inside: avoid;
    text-align: center;
  }}
  .fig-box img {{
    width: 100%;
    height: auto;
    max-height: 7.4in;
    object-fit: contain;
    border: 0.6px solid #e2e8f0;
  }}
  .caption {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 7.9pt;
    color: #334155;
    text-align: justify;
    margin-top: 3px;
    line-height: 1.3;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-family: "DejaVu Sans", sans-serif;
    font-size: 7.4pt;
    margin: 5px 0 8px 0;
    break-inside: avoid;
  }}
  th, td {{
    padding: 2.5px 4px;
    text-align: right;
    border-bottom: 0.5px solid #e2e8f0;
  }}
  th:first-child, td:first-child {{ text-align: left; }}
  thead th {{
    border-top: 1.2px solid #111827;
    border-bottom: 1.0px solid #111827;
    font-weight: 700;
    background: #f8fafc;
  }}
  tbody tr:last-child td {{ border-bottom: 1.2px solid #111827; }}
  .tbl-cap {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 7.8pt;
    font-weight: 700;
    color: #1e293b;
    margin: 6px 0 2px 0;
    break-after: avoid;
  }}
  ol.refs {{
    padding-left: 16px;
    margin: 4px 0;
    font-size: 8pt;
    line-height: 1.3;
  }}
  ol.refs li {{ margin-bottom: 3px; }}
  ul {{ margin: 3px 0 6px 15px; padding: 0; }}
  li {{ margin-bottom: 2.5px; }}
</style>
</head>
<body>
  <div class="header-block">
    <h1 class="title">The Illusion of Visual Erasure: An Empirical Security Analysis of Image, Document, and Container Redaction Failures — and a Formal Framework for Safe Redaction</h1>
    <p class="author">Aman Kumar (<code>@nighthawkk</code>)</p>
    <p class="affil">Independent Security Research &nbsp;·&nbsp; Project Repository: <code>github.com/nighthawkk/nothing-is-safe</code></p>
    <div class="abstract-box">
      <strong>Abstract—</strong>Visual redaction is routinely treated as an irreversible cryptographic erasure boundary: practitioners blur credentials, mosaic faces, paint translucent dark marker strokes, draw opaque rectangles in PDFs, or crop sensitive screen regions and publish the result. In reality, most widely deployed redaction workflows violate fundamental information-theoretic guarantees at one of three distinct layers: (1) <em>signal-preserving linear or bijective transforms</em> (polar swirl, Gaussian blur, mosaic pixelation), (2) <em>leaky overlay and metric channels</em> (unexcised PDF text streams, 8-bit alpha-blended highlighters, and proportional-font width oracles on 100%-opaque flattened boxes), and (3) <em>container persistence bugs</em> (un-truncated trailing DEFLATE streams past PNG <code>IEND</code>, exemplified by <em>aCropalypse</em> / CVE-2023-21036). We present a unified threat model and formal definition of <em>&epsilon;-irreversible visual redaction</em>, construct reproducible synthetic proofs-of-concept for six distinct attack vectors, and measure exact recovery cliffs across parameter sweeps. Our experiments demonstrate blind swirl inversion exceeding 28.6 dB PSNR at &theta;=4.0, 100% character-level recovery of blurred monospace tokens up to &sigma;=5.0 px and pixelated tokens up to 10×10 blocks, &ge;95.6% binary text recovery from 99.8%-opaque highlighters, 95.9%–98.3% candidate elimination via flattened black-box font-width leakage over a 500-identity directory, and up to 73.75% scanline recovery from improperly truncated PNGs. Finally, we introduce a five-rule safe-redaction engineering standard and release an open-source automated pre-publication gate (<code>redaction_audit.py</code>) alongside an interactive browser workbench.
    </div>
    <div class="keywords"><strong>Index Terms—</strong>Visual Redaction, Deconvolution, Depix, PDF Security, Side-Channel Leakage, aCropalypse, CVE-2023-21036, Information Theory.</div>
  </div>

  <div class="two-col">
    <h2>1. Introduction</h2>
    <p>Across engineering bug reports, journalism, legal discovery, and social media, visual redaction serves as the primary barrier separating public artifacts from sensitive secrets—API tokens, personal identities, and private UI panels. Yet security failures in redacted media rarely stem from exotic cryptanalysis; they stem from a pervasive broken mental model that equates <em>human illegibility</em> with <em>mathematical unrecoverability</em>.</p>
    <p>Whereas modern cryptography demands semantic security under explicit adversarial models, ad-hoc visual masking relies on intuitive impressions: a Gaussian blur looks smeared, a mosaic grid looks chunky, a dark 98%-opacity marker looks black to the eye, a tight black rectangle hides every pixel underneath, and a cropped screenshot no longer displays the bottom half in an image viewer. Each of those assumptions collapses under elementary signal processing, typesetting geometry, or file-format forensics.</p>
    <p>In this work, we systematically dissect six visual redaction myths spanning three architectural layers—pixel transforms, document/raster overlays, and container serialization—pair each with an open, deterministic synthetic PoC, map exact empirical recovery boundaries, and formalize a practical defensive workflow.</p>

    <h2>2. Threat Model &amp; Formalism</h2>
    <p>Consider a sensitive source artifact <i>X</i> containing a target region <i>S</i> drawn from a candidate universe <i>U</i> with prior distribution <i>P(S)</i> and Shannon entropy <i>H(S)</i> [4]. A redaction operator <i>R(X)</i> outputs a published artifact <i>Y</i>.</p>
    <div class="math-block">
      <b>Definition 1 (&epsilon;-Irreversible Redaction):</b> A redaction mechanism <i>R</i> is &epsilon;-irreversible with respect to sensitive sub-region <i>S</i> and adversary class <i>A</i> iff the conditional mutual information satisfies <i>I(S; R(X) | X &#92; S) &le; &epsilon;</i>, equivalently <i>H(S | Y, ctx) &ge; H(S) &minus; &epsilon;</i>.
    </div>
    <p>When <i>R</i> is implemented via a deterministic linear operator (blur, pixelation) or bijective coordinate map (swirl), the data-processing inequality leaves high conditional mutual information unless quantization noise collapses distinct inputs onto identical outputs. Even when <i>R</i> physically zeros every pixel inside bounding box <i>B</i>, <i>R</i> fails &epsilon;-irreversibility if the dimensions of <i>B</i> or positions of surrounding glyphs depend on <i>S</i>, or if bytes encoding <i>X</i> persist outside the parser's rendered viewport.</p>

    <div class="fig-box span-all">
      <img src="{f1}" alt="Figure 1: Six Visual Redaction Attacks" />
      <div class="caption"><strong>Fig. 1.</strong> End-to-end visual comparison across all six synthetic redaction failure modes studied in Track 01: original synthetic fixture (left), naive "redacted" output (center), and mathematical/forensic reconstruction (right).</div>
    </div>

    <h2>3. Signal-Preserving Image Filters</h2>
    <h3>3.1 Polar Swirl Inversion</h3>
    <p>Geometric swirl remaps each pixel within radius <i>R</i> via <i>&theta;' = &theta; + s(1 &minus; r/R)<sup>2</sup></i>. Because radius <i>r</i> is invariant under pure angular displacement, the transform is analytically bijective with exact inverse <i>s<sub>inv</sub> = &minus;s</i>. Crucially, even without knowing <i>s</i>, structured documents exhibit strong horizontal/vertical edge alignment when unswirled. We construct a dimensionless axis-alignment objective combining gradient orientation energy and line-projection variance:</p>
    <div class="math-block">
      J(ŝ) = E<sub>edge</sub>[(G<sub>x</sub><sup>2</sup> &minus; G<sub>y</sub><sup>2</sup>)<sup>2</sup> / (G<sub>x</sub><sup>2</sup> + G<sub>y</sub><sup>2</sup>)<sup>2</sup>] + &lambda;(Var<sub>y</sub>(&mu;<sub>x</sub>) + Var<sub>x</sub>(&mu;<sub>y</sub>))
    </div>
    <p>Normalizing by <i>(G<sub>x</sub><sup>2</sup> + G<sub>y</sub><sup>2</sup>)<sup>2</sup></i> eliminates the zero-interpolation bias that would otherwise penalize <i>ŝ &ne; 0</i>. Using coarse grid search plus golden-section refinement, Table I shows blind estimation recovers <i>s</i> within &le;0.018 error and restores &ge;28.66 dB PSNR across <i>s &isin; [0.5, 4.0]</i>.</p>

    <div class="tbl-cap">Table I. Polar Swirl Exact vs. Blind Recovery (640×320 Synthetic Card)</div>
    <table>
      <thead><tr><th>True &theta;</th><th>Est &theta;̂</th><th>Swirl PSNR</th><th>Exact PSNR</th><th>Blind PSNR</th><th>Blind SSIM</th></tr></thead>
      <tbody>{swirl_rows}</tbody>
    </table>

    <h3>3.2 Gaussian Blur Deconvolution &amp; Known-Font Beam Search</h3>
    <p>Gaussian blur <i>Y = G<sub>&sigma;</sub> * X + &eta;</i> attenuates high frequencies but remains invertible via regularized Wiener deconvolution [1] or iterative Richardson–Lucy (RL) updates [2, 3]. While generic deconvolution sharpens edges against sensor noise, structured secrets (tokens, keys) succumb far more decisively to the <strong>linearity of convolution</strong>: for ink masks <i>I = &Sigma;<sub>p</sub> I<sub>p</sub>(c<sub>p</sub>)</i> over a known monospace font and charset (|&Sigma;|=37), <i>G<sub>&sigma;</sub> * I = &Sigma;<sub>p</sub> (G<sub>&sigma;</sub> * I<sub>p</sub>(c<sub>p</sub>))</i>.</p>
    <p>Precomputing blurred single-glyph templates and running left-to-right beam search (<i>W=12</i>) with expected future-character lookahead achieves <strong>100.0% character and 100% exact-token accuracy</strong> across all 10 randomized 8-character synthetic tokens up to <i>&sigma;=5.0 px</i>, retaining 95.0% character accuracy (70% exact tokens) even at extreme <i>&sigma;=7.0 px</i> (Table II, Fig. 2a).</p>

    <div class="tbl-cap">Table II. Gaussian Blur Deconvolution &amp; Linear Beam Recovery (10×8-char Tokens)</div>
    <table>
      <thead><tr><th>&sigma; (px)</th><th>Blur PSNR</th><th>Wiener PSNR</th><th>RL PSNR</th><th>Beam Char</th><th>Exact Token</th></tr></thead>
      <tbody>{blur_rows}</tbody>
    </table>

    <h3>3.3 Mosaic Pixelation &amp; Blind Grid Phase Recovery</h3>
    <p>Deterministic pixelation partitions the canvas along grid phase <i>(o<sub>x</sub>, o<sub>y</sub>)</i> and replaces each <i>b×b</i> cell with its arithmetic mean—an exact linear projection [6, 7]. Because pixel differences vanish strictly inside blocks, computing 1D boundary jump profiles <i>|I[x+1]&minus;I[x]|</i> and picking the largest block size <i>b</i> whose interior jump energy ratio stays below <i>10<sup>&minus;3</sup></i> achieves <strong>100% blind detection</strong> of both <i>b</i> and arbitrary sub-block phases <i>(o<sub>x</sub>, o<sub>y</sub>)</i> across all 70 tested images. Vectorized block-sum beam search achieves <strong>100.0% accuracy up to <i>b=10 px</i></strong> and 93.8% at <i>b=14 px</i>, degrading smoothly to 75.0% at <i>b=16 px</i> where single blocks merge multi-glyph strokes (Table III, Fig. 2b).</p>

    <div class="tbl-cap">Table III. Depix Mosaic Grid Detection &amp; Block-Matching Recovery</div>
    <table>
      <thead><tr><th>Block b</th><th>Pix PSNR</th><th>Grid Det</th><th>Beam Char</th><th>Exact Token</th></tr></thead>
      <tbody>{pix_rows}</tbody>
    </table>

    <div class="fig-box span-all">
      <img src="{f2}" alt="Figure 2: Blur and Pixelation Curves" />
      <div class="caption"><strong>Fig. 2.</strong> (a) Gaussian blur PSNR recovery and known-font linear beam accuracy across &sigma; &isin; [1.0, 7.0] px. (b) Blind grid phase detection and linear block-matching recovery across mosaic block sizes b &isin; [4, 16] px.</div>
    </div>

    <h2>4. Overlay &amp; Typesetting Side-Channels</h2>
    <h3>4.1 PDF Content-Stream Overlays</h3>
    <p>Under the PDF 1.7 graphics model [11], drawing an opaque black rectangle (<code>re f</code>) over existing text operators leaves the underlying character stream intact. Auditing synthetic <code>reportlab</code> memos with <code>pypdf</code> content-stream parsing and bounding-box intersection detects and recovers 100% of hidden fields verbatim, whereas excising secret spans prior to rendering yields zero leaked tokens.</p>

    <h3>4.2 Translucent Alpha Highlighters &amp; The 8-Bit Quantization Cliff</h3>
    <p>Mobile markup brushes frequently composite dark ink at <i>&alpha; &lt; 1.0</i>. In 8-bit sRGB channels, background white (255) and black text (0) under black marker ink map to <i>round(255(1&minus;&alpha;))</i> and <i>0</i>. As long as <i>&Delta; = round(255(1&minus;&alpha;)) &ge; 1</i>—which holds whenever <i>&alpha; &le; 0.998</i>—linear contrast stretching followed by Otsu thresholding recovers the masked glyph mask cleanly. Table IV and Fig. 3 demonstrate 99.73% binary recovery at 98% opacity (<i>&Delta;=5</i>) and 95.66% even at 99.8% opacity (<i>&Delta;=1</i>), dropping abruptly to unrecoverable (<i>&Delta;=0</i>) strictly at <i>&alpha;=1.0</i>.</p>

    <div class="tbl-cap">Table IV. 8-Bit Highlighter Contrast Leakage vs. Opacity &alpha;</div>
    <table>
      <thead><tr><th>Opacity &alpha;</th><th>Surviving &Delta;</th><th>Recoverable</th><th>Otsu Binary Match</th></tr></thead>
      <tbody>{hl_rows}</tbody>
    </table>

    <div class="fig-box">
      <img src="{f3}" alt="Figure 3: Highlighter 8-bit Quantization Cliff" />
      <div class="caption"><strong>Fig. 3.</strong> Residual 8-bit dynamic range &Delta; and Otsu binary text match vs. highlighter opacity &alpha;, exposing the abrupt quantization cliff at &alpha; &ge; 99.8%.</div>
    </div>

    <h3>4.3 Flattened 100%-Opaque Black-Box Font-Width Oracle</h3>
    <p>Even when an image is properly flattened with strictly <i>#000000</i> pixels (<i>&alpha;=1.0, &Delta;=0</i>), a tight redaction box over proportional text (<code>LiberationSans</code>) leaks the exact rendered pixel width and FreeType kerning between the left and right surrounding anchor glyphs [8]. Across 25 randomly sampled targets from a 500-identity synthetic directory (initial entropy <i>H<sub>0</sub> = log<sub>2</sub>(500) = 8.966 bits</i>), measuring the visible pixel anchor gap at exact integer tolerance (<i>&tau;=0 px</i>) eliminates <strong>98.26% of candidates</strong> (mean 8.68 matches remaining; 6.09 bits leaked; Table V). Replacing tight variable boxes with a constant fixed-width bar anchors subsequent text independently of the secret, preserving all 500 candidates (<strong>0.00 bits leaked</strong>, Fig. 4).</p>

    <div class="tbl-cap">Table V. Proportional-Font Width Oracle Over 500 Synthetic Identities (22 pt)</div>
    <table>
      <thead><tr><th>Tol &tau;</th><th>Med</th><th>Mean</th><th>Eliminated</th><th>Leaked</th><th>Fixed-Safe</th></tr></thead>
      <tbody>{fw_rows}</tbody>
    </table>

    <div class="fig-box span-all">
      <img src="{f4}" alt="Figure 4: Font Width Oracle Entropy" />
      <div class="caption"><strong>Fig. 4.</strong> Flattened 100%-opaque black-box width oracle across tolerance &tau; &isin; [0, 3] px over N=500 synthetic identities: (a) remaining candidate entropy and (b) log-scale candidate collapse vs. fixed-width safe bars.</div>
    </div>

    <h2>5. Container Persistence: aCropalypse</h2>
    <p>Under CVE-2023-21036 [9], in-place cropping overwrites the original PNG from byte 0 without truncating the file descriptor, appending unparsed original <code>IDAT</code> chunks after the cropped image's <code>IEND</code> marker [10, 11]. By locating intact CRC-verified trailing <code>IDAT</code> fragments, bit-shifting across all 8 sub-byte alignments, and probing RFC 1951 dynamic Huffman block starts [10] with a pre-filled 32 KiB neutral LZ77 window while requiring genuine Adler-32 trailer termination (<i>4 &le; unused &le; 32</i>), we reconstruct the bottom portion of cropped screenshots.</p>
    <p>Table VI and Fig. 5 report recovery across six crop ratios on a textured 640×480 RGB screenshot (original size 209,712 bytes across seven 32 KiB <code>IDAT</code> chunks). Resynchronization exhibits a clean monotonic staircase governed by DEFLATE block boundaries: keeping 15%–25% recovers <strong>73.75%</strong> (354/480 rows), 35% recovers <strong>61.46%</strong> (295/480 rows, bottom MAE 1.95 levels), and 50% still recovers <strong>38.54%</strong> (185/480 rows). Only at 65%–80% kept height does recovery narrow to the final 19-row trailing block (3.96%), where elevated MAE reflects vertical PNG <code>Up</code>/<code>Paeth</code> filter propagation from missing predecessor rows until subsequent <code>None</code>/<code>Sub</code> scanlines re-anchor pixels. Stripping all bytes strictly past the first valid <code>IEND</code> reduces leaked trailer bytes to zero.</p>

    <div class="tbl-cap">Table VI. aCropalypse Recovery Across Crop Height Ratios (640×480 Synthetic PNG)</div>
    <table>
      <thead><tr><th>Crop Keep</th><th>Crop Bytes</th><th>Trailing B</th><th>Rows</th><th>Rec %</th><th>MAE</th></tr></thead>
      <tbody>{acro_rows}</tbody>
    </table>

    <div class="fig-box">
      <img src="{f5}" alt="Figure 5: aCropalypse Recovery Curve" />
      <div class="caption"><strong>Fig. 5.</strong> Recovered scanlines (%) and leaked trailing bytes past <code>IEND</code> across kept crop heights.</div>
    </div>

    <h2>6. Evolution: The 5-Rule Safe-Redaction Standard</h2>
    <p>Fixing visual redaction requires replacing perceptual assumptions with structural guarantees:</p>
    <ul>
      <li><strong>R1 — Excise, Never Filter:</strong> Replace sensitive pixels with uniform opaque color or fresh CSPRNG noise over generously padded bounds; ban blur, pixelation, and geometric warps as privacy controls.</li>
      <li><strong>R2 — Enforce 100% Alpha &amp; Fixed-Line Bars:</strong> Never redact with translucent brushes; mask proportional text using constant full-line or padded fixed-width bars that decouple suffix positions from secret width.</li>
      <li><strong>R3 — Strip Underlying Document Objects:</strong> Remove PDF text/vector/metadata streams under redaction zones rather than stacking opaque rectangles above live text.</li>
      <li><strong>R4 — Fresh-Buffer Container Re-encoding:</strong> Serialize redacted/cropped media into clean newly allocated buffers, stripping EXIF/XMP/PNG text chunks and guaranteeing zero trailing bytes past EOF.</li>
      <li><strong>R5 — Automated Pre-Publication Gate:</strong> Run <code>redaction_audit.py</code> in CI or sharing pipelines to block trailing container bytes, residual dark-box contrast deltas, mosaic grid periodicity, and PDF text-under-box overlaps.</li>
    </ul>

    <h2>7. Related Work &amp; Ethical Scope</h2>
    <p>Prior work established statistical HMM attacks against blurred and mosaiced text (Hill et al. [6]), known-font linear matching for pixelation (Mellema's <em>Depix</em> [7]), PDF glyph-shift/width side-channels (Bland et al. [8]), and container truncation failures (Aarons &amp; Buchanan [9]). Our contribution unifies all three layers under one reproducible mathematical and empirical framework, introduces a dimensionless axis-alignment blind swirl solver alongside quantized 8-bit highlighter boundary analysis, and ships a unified defensive auditor and live educational workbench.</p>
    <p>All code, fixtures, benchmarks, and visual examples in this study operate strictly on locally generated synthetic data (dummy tokens, RFC 2606 <code>.example</code> addresses, and synthetic screenshots) strictly for defensive engineering education.</p>

    <h2>8. Conclusion</h2>
    <p>Across six distinct attack vectors, we demonstrated that visual illegibility offers little protection against signal processing, font-metric geometry, and container forensics. By retiring lossy filters and naive overlays in favor of physical object excision, fixed-width masking, clean buffer serialization, and automated pre-publication auditing, engineering teams can close the gap between what looks erased and what is actually irreversible.</p>

    <h2>References</h2>
    <ol class="refs">
      <li>N. Wiener, <em>Extrapolation, Interpolation, and Smoothing of Stationary Time Series</em>. MIT Press, 1949.</li>
      <li>W. H. Richardson, "Bayesian-based iterative method of image restoration," <em>J. Opt. Soc. Am.</em>, vol. 62, no. 1, pp. 55–59, 1972.</li>
      <li>L. B. Lucy, "An iterative technique for the rectification of observed distributions," <em>Astron. J.</em>, vol. 79, pp. 745–754, 1974.</li>
      <li>C. E. Shannon, "A mathematical theory of communication," <em>Bell Syst. Tech. J.</em>, vol. 27, no. 3, pp. 379–423, 1948.</li>
      <li>Z. Wang, A. C. Bovik, H. R. Sheikh, and E. P. Simoncelli, "Image quality assessment: from error visibility to structural similarity," <em>IEEE Trans. Image Process.</em>, vol. 13, no. 4, pp. 600–612, 2004.</li>
      <li>S. Hill, Z. Zhou, L. Saul, and H. Shacham, "On the (in)effectiveness of mosaicing and blurring as tools for document redaction," <em>PoPETs</em>, vol. 2016, no. 4, pp. 403–417, 2016.</li>
      <li>S. Mellema, "Depix: Recovering passwords from pixelized screenshots using linear box-filter inversion," 2020.</li>
      <li>M. Bland, A. Iyer, and K. Levchenko, "Story beyond the eye: Glyph positions break PDF text redaction," <em>PoPETs</em>, vol. 2023, no. 3, pp. 43–61, 2023.</li>
      <li>S. Aarons and D. Buchanan, "aCropalypse: Partial recovery of truncated-failure cropped PNG screenshots (CVE-2023-21036)," 2023.</li>
      <li>L. P. Deutsch, "DEFLATE compressed data format specification version 1.3," IETF RFC 1951, 1996.</li>
      <li>ISO/IEC 15948:2004 (PNG) &amp; ISO 32000-1:2008 (PDF 1.7) Specifications.</li>
    </ol>
  </div>
</body>
</html>"""


def main() -> None:
    res = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    html = build_html(res)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.pdf(
            path=str(OUT_PDF),
            format="Letter",
            margin={"top": "0.62in", "bottom": "0.65in", "left": "0.58in", "right": "0.58in"},
            display_header_footer=True,
            header_template=(
                '<div style="width:100%;font-size:7pt;font-family:DejaVu Sans,sans-serif;color:#64748b;'
                'padding:0 0.58in;display:flex;justify-content:space-between;">'
                '<span>The Illusion of Visual Erasure</span>'
                '<span>Nothing Is Safe · Track 01</span></div>'
            ),
            footer_template=(
                '<div style="width:100%;font-size:7.5pt;font-family:DejaVu Sans,sans-serif;color:#475569;'
                'padding:0 0.58in;display:flex;justify-content:space-between;">'
                '<span>Aman Kumar (@nighthawkk) · Independent Security Research</span>'
                '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>'
            ),
            print_background=True,
        )
        browser.close()
    print(f"Generated {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
