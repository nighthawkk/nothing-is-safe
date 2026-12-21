"""Build publication-grade two-column academic paper.pdf from results.json and figures."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

import pymupdf
from playwright.sync_api import sync_playwright

PAPER_DIR = Path(__file__).resolve().parent
TRACK_DIR = PAPER_DIR.parent
RESULTS_JSON = BENCH_DIR = TRACK_DIR / "benchmarks" / "results.json"
REALWORLD_JSON = TRACK_DIR / "benchmarks" / "realworld_results.json"
VALIDATION_JSON = TRACK_DIR / "defensive_validation" / "validation_results_v1.json"
VALIDATION_V2_JSON = TRACK_DIR / "defensive_validation" / "validation_results_v2.json"
FIG_DIR = PAPER_DIR / "figures"
OUT_PDF = PAPER_DIR / "paper.pdf"
ANON_PDF = PAPER_DIR / "paper_anonymous.pdf"


def _fig_b64(filename: str) -> str:
    data = (FIG_DIR / filename).read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def build_html(res: dict, rw: dict, val: dict | None = None, val2: dict | None = None, anonymous: bool = False) -> str:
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
        f"<td>{r['grid_detect_pct']:.0f}%</td><td><b>{r['beam_char_acc']:.2f}%</b></td>"
        f"<td>{r['beam_exact_token_pct']:.0f}%</td></tr>"
        for r in res["pixelation"]
    )
    hl_rows = "".join(
        f"<tr><td>{r['alpha']*100:.1f}%</td><td>{r['delta_levels']}</td>"
        f"<td>{'Yes' if r['recoverable'] else 'No'}</td>"
        f"<td><b>{r['binary_accuracy_pct']:.2f}%</b></td></tr>"
        for r in res["highlighter"]
    )
    fw_rows = "".join(
        f"<tr><td>±{int(r['tolerance_px'])} px</td><td>{r['tight_median_matches']:.0f}</td>"
        f"<td>{r['tight_mean_matches']:.2f}</td><td><b>{r['tight_mean_reduction_pct']:.2f}%</b></td>"
        f"<td>{r['tight_mean_leaked_bits']:.3f} b</td><td>{r['safe_mean_matches']:.0f} (0.00 b)</td></tr>"
        for r in res["font_width"]["by_tolerance"]
    )
    acro_rows = "".join(
        f"<tr><td>{r['crop_ratio_pct']:.0f}% ({r['crop_height_px']} px)</td>"
        f"<td>{r['cropped_bytes']:,}</td><td>{r['trailing_bytes']:,}</td>"
        f"<td>{r['recovered_rows']}/480</td><td><b>{r['recovery_pct']:.1f}%</b></td>"
        f"<td>{r['bottom_mae']:.2f}</td></tr>" if r["bottom_mae"] is not None else
        f"<tr><td>{r['crop_ratio_pct']:.0f}% ({r['crop_height_px']} px)</td>"
        f"<td>{r['cropped_bytes']:,}</td><td>{r['trailing_bytes']:,}</td>"
        f"<td>0/480</td><td>0.0%</td><td>N/A</td></tr>"
        for r in res["acropalypse"]
    )

    p1 = rw["pillar1_live_tools"]
    im = p1["imagemagick"]
    gp = p1["gimp"]
    ob = p1["office_and_browser"]
    pp = p1["pdf_pipelines"]
    pm = pp["pymupdf_modes"]

    live_tool_rows = "".join([
        f"<tr><td>ImageMagick 6.9.12</td><td>-gaussian-blur / -scale</td><td>5 tok (σ=4; b=8)</td><td><b>40/40 ({im['blur']['sigma_4.0']['char_acc_pct']:.1f}%)</b> / <b>40/40 ({im['pixelate_scale']['block_8']['char_acc_pct']:.1f}%)</b></td><td>Filter leak</td></tr>",
        f"<tr><td>ImageMagick 6.9.12</td><td>-swirl 140 / -crop / draw</td><td>1 each (+64+112; α=95%)</td><td><b>{im['swirl_140deg']['blind_rec_psnr']:.2f} dB</b>; caNv; <b>{im['alpha_95_draw']['binary_accuracy_pct']:.2f}%</b></td><td>Findings (caNv / α=95%)</td></tr>",
        f"<tr><td>GIMP 2.10.36</td><td>gegl:pixelize / plug-in-gauss</td><td>4 tok (b=8; 9 px)</td><td>sRGB 6/32 ({gp['pixelize_8px']['naive_srgb_char_acc_pct']:.2f}%) vs Lin <b>32/32 ({gp['pixelize_8px']['linear_light_char_acc_pct']:.1f}%)</b>; <b>32/32</b></td><td>Linear-light shift</td></tr>",
        f"<tr><td>GIMP 2.10.36</td><td>Overlay layers (95% / 100%)</td><td>1 fixture each</td><td>95%: Δ={gp['overlay_95_pct']['delta_levels']} (<b>{gp['overlay_95_pct']['binary_accuracy_pct']:.2f}%</b>); 100%: Δ=0</td><td>95% FAIL / 100% meta*</td></tr>",
        f"<tr><td>LibreOffice 24.2.7</td><td>HTML to PDF black box</td><td>1 memo (2 secrets)</td><td><b>{ob['libreoffice_writer']['secrets_recovered']}/2 ({ob['libreoffice_writer']['recovered_pct']:.0f}%)</b> text</td><td>Findings (PDF overlay)</td></tr>",
        f"<tr><td>Inkscape 1.2.2</td><td>SVG rect over text</td><td>1 memo (2 secrets)</td><td><b>{ob['inkscape']['secrets_recovered']}/2 ({ob['inkscape']['recovered_pct']:.0f}%)</b> text</td><td>Findings (PDF overlay)</td></tr>",
        f"<tr><td>Chromium Headless</td><td>Print-to-PDF overlay</td><td>1 memo (2 secrets)</td><td><b>{ob['chromium_print_to_pdf']['secrets_recovered']}/2 ({ob['chromium_print_to_pdf']['recovered_pct']:.0f}%)</b> text</td><td>Findings (PDF overlay)</td></tr>",
        f"<tr><td>Ghostscript 10.02.1</td><td>pdfwrite vs png16m 150 DPI</td><td>1 memo (2 secrets)</td><td>pdfwrite <b>2/2 ({pp['ghostscript']['pdfwrite_text_recovered_pct']:.0f}%)</b> vs png16m <b>0/2 ({pp['ghostscript']['raster_150dpi_text_recovered_pct']:.0f}%)</b></td><td>Findings / No findings</td></tr>",
        f"<tr><td>qpdf 11.9 &amp; pikepdf 10.18</td><td>--linearize / save</td><td>1 memo each (2 secrets)</td><td><b>2/2 ({pp['qpdf']['text_recovered_pct']:.0f}%)</b> text preserved in each</td><td>Findings (overlay intact)</td></tr>",
        f"<tr><td>PyMuPDF 2.2 Modes A–D</td><td>draw_rect / apply_redactions</td><td>1 dual-layer PDF</td><td>A: text; B: image XObj; C: rev; <b>D: []</b></td><td>A–C findings; D clean</td></tr>",
    ])

    p2 = rw["pillar2_oss_source"]
    oss_repo_rows = "".join(
        f"<tr><td>{r['tool']}</td><td><code>{r['commit'][:8]}</code> ({r['date']})</td>"
        f"<td><code>{r['mechanisms'][0]['file']}:{r['mechanisms'][0]['lines']}</code></td>"
        f"<td>{r['mechanisms'][0]['default_params']}</td>"
        f"<td>{'Interior un-sampled' if 'SAFE' in r['mechanisms'][0]['verdict'] else 'VULNERABLE'}</td></tr>"
        for r in p2["audited_repositories"]
    )
    sh_map = {r["pixel_size"]: r for r in p2["sharex_pixelate_attack"]}
    ks_map = {r["obfuscate_factor"]: r for r in p2["ksnip_iir_blur_attack"]}
    fl_ctrl = p2["flameshot_safe_control"]
    oss_attack_rows = "".join([
        f"<tr><td>ShareX PixelateAnnotation (Linear/Nearest)</td><td>pixelSize={k}{' (default)' if sh_map[k]['is_default'] else ''}</td><td><b>{sh_map[k]['char_acc_pct']:.2f}% ({int(round(sh_map[k]['char_acc_pct']*0.8))}/80)</b></td><td>{int(round(sh_map[k]['exact_token_pct']/10))}/10</td></tr>"
        for k in (6, 8, 10, 12)
    ] + [
        f"<tr><td>ksnip ImageBlurrer (4-pass IIR EMA)</td><td>factor={k}, α={ks_map[k]['iir_alpha']}{' (default)' if ks_map[k]['is_default'] else ''}</td><td><b>{ks_map[k]['char_acc_pct']:.2f}% ({int(round(ks_map[k]['char_acc_pct']*0.8))}/80)</b></td><td>{int(round(ks_map[k]['exact_token_pct']/10))}/10</td></tr>"
        for k in (4, 6, 8, 10, 12)
    ] + [
        f"<tr><td>Flameshot PixelateTool (outer-fringe noise control)</td><td>useInsecurePixelate=false, size=3</td><td><b>{fl_ctrl['char_acc_pct']:.2f}% ({int(round(fl_ctrl['char_acc_pct']*0.8))}/80)</b></td><td>{int(round(fl_ctrl['exact_token_pct']/10))}/10</td></tr>"
    ])

    p3 = rw["pillar3_compression"]
    hm_idx = {(r["alpha_pct"], r["codec"]): r for r in p3["highlighter_matrix"]}
    comp_hl_rows = "".join(
        f"<tr><td>{ap:g}%</td>"
        f"<td><b>{hm_idx[(ap,'png_lossless')]['ink_f1_pct']:.1f}%</b></td>"
        f"<td>{hm_idx[(ap,'jpeg_q95_444')]['ink_f1_pct']:.1f}%</td>"
        f"<td>{hm_idx[(ap,'jpeg_q85_420')]['ink_f1_pct']:.1f}%</td>"
        f"<td>{hm_idx[(ap,'jpeg_q75_420')]['ink_f1_pct']:.1f}%</td>"
        f"<td>{hm_idx[(ap,'webp_q85')]['ink_f1_pct']:.1f}%</td>"
        f"<td>{hm_idx[(ap,'webp_q75')]['ink_f1_pct']:.1f}%</td></tr>"
        for ap in (80.0, 95.0, 98.0, 99.0, 99.5, 99.8)
    )

    p4 = rw["pillar4_multifont"]
    mf_map = {(r["font_key"], r["entity"]): r for r in p4["matrix"]}
    mf_rows = ""
    for fspec in p4["fonts"]:
        fk = fspec["key"]
        for ek, elbl in (("names", "Names"), ("emails", "Emails"), ("dates_ids", "Dates/IDs")):
            row = mf_map[(fk, ek)]
            v05 = row["vector_pdf_11pt"]["by_tolerance"][0]
            v25 = row["vector_pdf_11pt"]["by_tolerance"][1]
            r0 = row["raster_22pt"]["by_tolerance"][0]
            r1 = row["raster_22pt"]["by_tolerance"][1]
            mf_rows += (
                f"<tr><td>{fspec['label'] if ek == 'names' else ''}</td>"
                f"<td>{elbl}</td>"
                f"<td><b>{v05['leaked_bits']:.2f} b</b> ({v05['mean_matches']:.1f})</td>"
                f"<td>{v25['leaked_bits']:.2f} b ({v25['mean_matches']:.1f})</td>"
                f"<td><b>{r0['leaked_bits']:.2f} b</b> ({r0['mean_matches']:.1f})</td>"
                f"<td>{r1['leaked_bits']:.2f} b ({r1['mean_matches']:.1f})</td>"
                f"<td>0.00 b (1000)</td></tr>"
            )

    sw_map = {(r["font_key"], r["font_size_pt"]): r for r in p4["size_sweep"]}
    size_rows = "".join(
        f"<tr><td>{pt} pt</td>"
        f"<td>{sw_map[('carlito', pt)]['tol_0_elim_pct']:.2f}%</td><td><b>{sw_map[('carlito', pt)]['tol_0_leaked_bits']:.2f} b</b></td>"
        f"<td>{sw_map[('carlito', pt)]['tol_1_leaked_bits']:.2f} b</td>"
        f"<td>{sw_map[('roboto', pt)]['tol_0_elim_pct']:.2f}%</td><td><b>{sw_map[('roboto', pt)]['tol_0_leaked_bits']:.2f} b</b></td>"
        f"<td>{sw_map[('roboto', pt)]['tol_1_leaked_bits']:.2f} b</td></tr>"
        for pt in (11, 14, 18, 22)
    )

    p5 = rw["pillar5_device_and_chat_captures"]
    c5 = {s["filename"]: s for s in p5["samples"]}
    win_sh = c5["win_snipping_black_shape.png"]["targeted_recovery"]["width_oracle_recovery"]
    and_pt = c5["android_pen_tight.jpg"]["targeted_recovery"]["width_oracle_recovery"]
    dis_hl = {b["band"]: b for b in c5["discord_highlighter.png"]["targeted_recovery"]["highlighter_recovery"]}
    wa_hl = {b["band"]: b for b in c5["whatsapp_std_highlighter.jpeg"]["targeted_recovery"]["highlighter_recovery"]}
    dis_px = c5["discord_pixelated.png"]["targeted_recovery"]["depix_recovery"]
    wa_px = c5["whatsapp_std_pixelated.jpeg"]["targeted_recovery"]["depix_recovery"]
    ios_mp = c5["ios_markup_highlighter_3pass.jpeg"]["targeted_recovery"]["multipass_stroke_analysis"]
    device_cap_rows = "".join([
        f"<tr><td>Microsoft Edge (Win)</td><td>PDF Draw (/Ink + incr; n=1)</td><td>{c5['win_edge_pdf_draw.pdf']['file_bytes']:,} B PDF</td><td><b>1/1 covered</b> under /Ink (3/3 in PDF); TZ/UUID</td><td>FAIL (overlay)</td></tr>",
        f"<tr><td>Windows Snipping Tool</td><td>Filled black shape (tight; n=1)</td><td>{c5['win_snipping_black_shape.png']['file_bytes']:,} B PNG</td><td>&Delta;=0; <b>{win_sh['observed_anchor_gap_px']} px</b> gap: <b>{win_sh['tol_0_matches']}/1,000</b> (&approx;{win_sh['tol_0_leaked_bits']:.2f} b); {win_sh['tol_1_matches']} at &plusmn;1 px</td><td>Width leak</td></tr>",
        f"<tr><td>Windows Photos</td><td>In-place crop above Y=300 (n=1)</td><td>{c5['win_photos_crop_inplace.png']['file_bytes']:,} B PNG</td><td>0 trailing B; 0 metadata chunks</td><td>No trailer/meta obs.</td></tr>",
        f"<tr><td>Android Markup</td><td>Freehand black pen (tight; n=1)</td><td>{c5['android_pen_tight.jpg']['file_bytes']:,} B JPG</td><td>Opaque core; <b>{and_pt['observed_anchor_gap_px']} px</b> gap: <b>{and_pt['tol_0_matches']}/1,000</b> (&approx;{and_pt['tol_0_leaked_bits']:.2f} b); {and_pt['tol_1_matches']} at &plusmn;1 px</td><td>Width leak</td></tr>",
        f"<tr><td>Android Photos</td><td>Crop above Y=300 (n=1)</td><td>{c5['android_crop.jpg']['file_bytes']:,} B JPG</td><td>0 trailing EOI B; 0 EXIF/thumb</td><td>No trailer/EXIF obs.</td></tr>",
        f"<tr><td>iOS Files PDF Markup</td><td>PencilKit /Stamp (/AP + /PPK; n=1)</td><td>{c5['ios_markup_memo.pdf']['file_bytes']:,} B PDF</td><td><b>2/2 covered</b> under /AP (3/3 in PDF); empty /C</td><td>FAIL (/AP check)</td></tr>",
        f"<tr><td>iOS Photos Markup</td><td>Black highlighter (3 passes; n=1)</td><td>{c5['ios_markup_highlighter_3pass.jpeg']['file_bytes']:,} B JPG</td><td>Core med={ios_mp['core_median_lum']:.0f}; feathered edge lum max={ios_mp['feathered_left_max_lum']:.0f}/{ios_mp['feathered_right_max_lum']:.0f}</td><td>Edge variation</td></tr>",
        f"<tr><td>Discord (Desktop/Web)</td><td>95%/98% marker (n=1) &amp; 8×8 pix (n=1)</td><td>PNG re-encode</td><td>95%: <b>{dis_hl['band_95']['ink_f1_pct']:.1f}%</b>, 98%: <b>{dis_hl['band_98']['ink_f1_pct']:.1f}%</b> F1; Depix <b>1/1 (9/9 ch)</b></td><td>FAIL (pixel)</td></tr>",
        f"<tr><td>Discord (Desktop/Web)</td><td>aCropalypse (n=1) &amp; EXIF thumb (n=1)</td><td>PNG / JPG</td><td>143,118 B trailer &rarr; 0 B; 160×120 thumb stripped</td><td>Container stripped</td></tr>",
        f"<tr><td>WhatsApp (Standard)</td><td>95%/98% marker (n=1) &amp; 8×8 pix (n=1)</td><td>JPEG (Q&approx;90)</td><td>95%: <b>{wa_hl['band_95']['ink_f1_pct']:.1f}%</b>, 98%: <b>{wa_hl['band_98']['ink_f1_pct']:.1f}%</b> F1; Depix <b>1/1 (diff=0)</b></td><td>FAIL (pixel)</td></tr>",
        f"<tr><td>WhatsApp (Standard)</td><td>aCropalypse (n=1) &amp; EXIF thumb (n=1)</td><td>JPEG transcode</td><td>143,118 B trailer &rarr; 0 B; 160×120 thumb stripped</td><td>Container stripped</td></tr>",
    ])

    f1 = _fig_b64("fig1_visual_showcase.png")
    f2 = _fig_b64("fig2_blur_pixel_curves.png")
    f3 = _fig_b64("fig3_highlighter_cliff.png")
    f4 = _fig_b64("fig4_font_width_entropy.png")
    f5 = _fig_b64("fig5_acropalypse_recovery.png")
    f6 = _fig_b64("fig6_realworld_tool_matrix.png")
    f7 = _fig_b64("fig7_compression_heatmaps.png")
    f8 = _fig_b64("fig8_multifont_corpus_leakage.png")

    if val is None and VALIDATION_JSON.exists():
        val = json.loads(VALIDATION_JSON.read_text(encoding="utf-8"))
    if val2 is None and VALIDATION_V2_JSON.exists():
        val2 = json.loads(VALIDATION_V2_JSON.read_text(encoding="utf-8"))
    val_h = val["summary_by_split"]["holdout"]
    v_rq1 = val_h["rq1_defensive_workflow_paired_eval"]
    v_rq2 = val_h["rq2_auditor_screening_eval"]
    val2_h = val2["summary_holdout_v2"]
    v2_rq1 = val2_h["rq1_defensive_workflow_paired_eval"]
    v2_rq2 = val2_h["rq2_auditor_screening_eval"]
    pending_n = len(val2.get("pending_external_platform_experiments", []))
    pilot_rows = "".join([
        f"<tr><td>RQ1: Defensive pairs (v2.0.0 indep.)</td><td>Clean across 5 axes</td><td><b>{v_rq1['independent_defensive_pairs_clean']}/{v_rq1['independent_defensive_pairs_total']}</b></td><td>[{v_rq1['independent_defensive_pairs_ci95'][0]:.3f}, {v_rq1['independent_defensive_pairs_ci95'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ1: Incl. repeated variants (v2.0.0)</td><td>Clean (descriptive)</td><td>{v_rq1['all_defensive_variants_clean']}/{v_rq1['all_defensive_variants_total']}</td><td>N/A (clustered)</td></tr>",
        f"<tr><td>RQ1: Tight-box neg. ctrl (v2.0.0)</td><td>Flagged divergence</td><td>{v_rq1['negative_paired_controls_flagged_divergence']}/{v_rq1['negative_paired_controls_total']}</td><td>N/A (n=1)</td></tr>",
        f"<tr><td>RQ2: Unsafe in-scope (v2.0.0)</td><td>Blocked correctly</td><td><b>{v_rq2['unsafe_labeled_in_scope']['detected_blocking']}/{v_rq2['unsafe_labeled_in_scope']['total']}</b></td><td>[{v_rq2['unsafe_labeled_in_scope']['ci95_detected'][0]:.3f}, {v_rq2['unsafe_labeled_in_scope']['ci95_detected'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ2: Clean controls (v2.0.0)</td><td>Blocking false alarms</td><td><b>{v_rq2['clean_redacted_control']['false_alarm_blocking']}/{v_rq2['clean_redacted_control']['total']}</b></td><td>[{v_rq2['clean_redacted_control']['ci95_false_alarm_blocking'][0]:.3f}, {v_rq2['clean_redacted_control']['ci95_false_alarm_blocking'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ2: Benign dark graphics (v2.0.0)</td><td>Clean / warn / block FA</td><td>{v_rq2['benign_dark_graphic']['clean_no_findings']} / {v_rq2['benign_dark_graphic']['advisory_warning_only']} / <b>{v_rq2['benign_dark_graphic']['false_alarm_blocking']}</b> of {v_rq2['benign_dark_graphic']['total']}</td><td>FA [{v_rq2['benign_dark_graphic']['ci95_false_alarm_blocking'][0]:.3f}, {v_rq2['benign_dark_graphic']['ci95_false_alarm_blocking'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ1: Fresh pairs (v2.1.0 indep.)</td><td>Clean across 5 axes</td><td><b>{v2_rq1['independent_defensive_pairs_clean']}/{v2_rq1['independent_defensive_pairs_total']}</b></td><td>[{v2_rq1['independent_defensive_pairs_ci95'][0]:.3f}, {v2_rq1['independent_defensive_pairs_ci95'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ1: Fresh neg. ctrl (v2.1.0)</td><td>Flagged divergence</td><td>{v2_rq1['negative_paired_controls_flagged_divergence']}/{v2_rq1['negative_paired_controls_total']}</td><td>N/A (n=1)</td></tr>",
        f"<tr><td>RQ2: Fresh unsafe in-scope (v2.1.0)</td><td>Blocked (incl. 3 adv. PDF)</td><td><b>{v2_rq2['unsafe_labeled_in_scope']['detected_blocking']}/{v2_rq2['unsafe_labeled_in_scope']['total']}</b></td><td>[{v2_rq2['unsafe_labeled_in_scope']['ci95_detected'][0]:.3f}, {v2_rq2['unsafe_labeled_in_scope']['ci95_detected'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ2: Fresh out-of-scope (v2.1.0)</td><td>Blocked / unverified</td><td>{v2_rq2['unsafe_labeled_out_of_scope']['detected_blocking']}/{v2_rq2['unsafe_labeled_out_of_scope']['total']} / {v2_rq2['unsafe_labeled_out_of_scope']['surfaced_in_unverified_risks']}/{v2_rq2['unsafe_labeled_out_of_scope']['total']}</td><td>N/A (n=2)</td></tr>",
        f"<tr><td>RQ2: Fresh clean controls (v2.1.0)</td><td>Blocking false alarms</td><td><b>{v2_rq2['clean_redacted_control']['false_alarm_blocking']}/{v2_rq2['clean_redacted_control']['total']}</b></td><td>[{v2_rq2['clean_redacted_control']['ci95_false_alarm_blocking'][0]:.3f}, {v2_rq2['clean_redacted_control']['ci95_false_alarm_blocking'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ2: Fresh benign dark (v2.1.0)</td><td>Clean / warn / block FA</td><td>{v2_rq2['benign_dark_graphic']['clean_no_findings']} / {v2_rq2['benign_dark_graphic']['advisory_warning_only']} / <b>{v2_rq2['benign_dark_graphic']['false_alarm_blocking']}</b> of {v2_rq2['benign_dark_graphic']['total']}</td><td>FA [{v2_rq2['benign_dark_graphic']['ci95_false_alarm_blocking'][0]:.3f}, {v2_rq2['benign_dark_graphic']['ci95_false_alarm_blocking'][1]:.3f}]</td></tr>",
        f"<tr><td>RQ2: Incomplete/unsup. (v2.0 &amp; v2.1)</td><td>Blocked non-cleanly</td><td><b>{v_rq2['incomplete_or_unsupported']['blocked_correctly']}/{v_rq2['incomplete_or_unsupported']['total']}</b> &amp; <b>{v2_rq2['incomplete_or_unsupported']['blocked_correctly']}/{v2_rq2['incomplete_or_unsupported']['total']}</b></td><td>N/A (n=3 ea.)</td></tr>",
        f"<tr><td>External OS/chat platforms</td><td>macOS, Slack, Telegram, mobile</td><td>{pending_n} pending</td><td>Not run</td></tr>",
    ])

    if anonymous:
        author_html = '<p class="author">Anonymous Author(s)</p>'
        affil_html = '<p class="affil">Double-Blind Review Submission &nbsp;·&nbsp; Code and Benchmark Artifacts Packaged for Evaluation</p>'
    else:
        author_html = '<p class="author">Aman Kumar (<code>@nighthawkk</code>)</p>'
        affil_html = '<p class="affil">Independent Security Research &nbsp;·&nbsp; Project Repository: <code>github.com/nighthawkk/nothing-is-safe</code></p>'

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
    text-align: left;
    break-inside: avoid;
    break-after: avoid;
  }}
  h3 {{
    font-family: "DejaVu Sans", sans-serif;
    font-size: 9.2pt;
    font-weight: 700;
    color: #1e293b;
    margin: 8px 0 3px 0;
    text-align: left;
    break-inside: avoid;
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
    margin: 8px 0;
    break-inside: avoid;
  }}
  .tbl-block {{
    break-inside: avoid;
    margin: 5px 0 8px 0;
  }}
  .fig-box {{
    margin: 7px 0;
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
    margin: 4px 0 7px 0;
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
    margin: 5px 0 2px 0;
    text-align: left;
    break-inside: avoid;
    break-after: avoid;
  }}
  ol.refs {{
    padding-left: 16px;
    margin: 3px 0;
    font-size: 7.4pt;
    line-height: 1.23;
  }}
  ol.refs li {{ margin-bottom: 2px; }}
  ul {{ margin: 3px 0 5px 15px; padding: 0; }}
  li {{ margin-bottom: 2px; }}
</style>
</head>
<body>
  <div class="header-block">
    <h1 class="title">The Illusion of Visual Erasure: What Survives Redaction Across Editors, PDFs, and Messaging Apps</h1>
    {author_html}
    {affil_html}
    <div class="abstract-box">
      <strong>Abstract:</strong> Visual redaction is routinely treated as an irreversible erasure boundary: practitioners blur credentials, pixelate tokens, paint translucent dark marker strokes, draw opaque rectangles in PDFs, or crop sensitive screen regions and publish the result. To measure what actually survives across modern software stacks, we organize redaction failures into three architectural layers: (1) <em>signal-preserving spatial transforms</em> (polar swirl, Gaussian blur, mosaic pixelation), (2) <em>leaky overlay and metric channels</em> (unexcised PDF text or image streams, 8-bit alpha-blended highlighters, and proportional-font width oracles on 100%-opaque flattened boxes), and (3) <em>container persistence bugs</em> (un-truncated trailing DEFLATE streams past PNG <code>IEND</code> or virtual-canvas crop chunks). Using conditional mutual information <i>I(S; Y | C) = H(S | C) &minus; H(S | Y, C)</i> in bits (where <i>C</i> is explicitly permitted public context fixed before export and <i>Y</i> is the full released artifact) as an accounting model, we pair six deterministic synthetic text/document attacks under stated priors with a comparative empirical study across 9 live desktop/PDF tools and libraries, 6 pinned open-source repositories (source inspection plus Python reimplementations), 15 manual end-to-end captures from proprietary OS editors and live chat services across 5 platforms and 9 distinct app/workflow pairings (Windows Snipping Tool/Photos/Edge, Android Markup/Photos, iOS Markup/Files PDF, Discord, and WhatsApp), a local 7-codec Pillow JPEG/WebP matrix, and a 6-font by 3-entity (<i>N=1,000</i>, <i>m=30</i> targets) vector-versus-raster corpus. Our measurements recover 40/40 characters (5/5 tokens) from ImageMagick blur/pixelation and 32/32 (4/4 tokens) from GIMP 2.10 Gaussian blur, expose linear-RGB compositing in GIMP <code>gegl:pixelize</code> (6/32 chars, 18.75% naive sRGB vs. <b>32/32, 100.0%</b> after IEC 61966-2-1 linearization), recover 79/80 chars ({sh_map[10]['char_acc_pct']:.2f}%, 9/10 tokens) on a Python reimplementation of ShareX default pixelation and 66/80 ({ks_map[10]['char_acc_pct']:.2f}%, 3/10 tokens) on ksnip 4-pass IIR blur while Flameshot's outer-fringe control stays near chance (3/80, {fl_ctrl['char_acc_pct']:.2f}%, 0/10 tokens), show on single-upload probes that live WhatsApp Standard JPEG transcoding retains 97.6%/89.3% pixel-level highlighter Interior Ink F1 (1 two-band probe) and decodes the single reused 8×8 pixelated probe token (1/1 token, 9/9 chars, <code>K7M4-P9R2</code>), recover every covered target beneath Microsoft Edge <code>/Ink</code> (1/1 covered; 3/3 in PDF) and iOS Quartz <code>/Stamp</code> PencilKit (2/2 covered; 3/3 in PDF) annotations, and retain 28/1,000 exact-match candidates (<code>log<sub>2</sub>(1000/28) &approx; 5.16</code> bits exact-match candidate-set reduction; 62 candidates at <code>&plusmn;1 px</code>) on single Windows Snipping Tool and Android pen captures (up to 8.59 mean log-ratio bits on 11 pt vector PDFs). Finally, we release an expanded pre-publication screening auditor (<code>redaction_audit.py</code>, Schema v2.0) that separates findings, check coverage, and unverified risks rather than certifying an <i>&epsilon;</i> bound, and evaluate it separately in a small synthetic defensive validation pilot.
    </div>
    <div class="keywords"><strong>Index Terms:</strong> Visual Redaction, Deconvolution, Depix, PDF Security, Side-Channel Leakage, Lossy Compression, aCropalypse, CVE-2023-21036.</div>
  </div>

  <div class="two-col">
    <h2>1. Introduction</h2>
    <p>Across engineering bug reports, journalism, legal discovery, and chat platforms, visual redaction is the primary barrier separating public artifacts from sensitive secrets: API tokens, personal identities, and private UI panels. Security failures in redacted media stem from a flawed mental model that equates <em>human illegibility</em> with <em>mathematical unrecoverability</em>.</p>
    <p>Whereas modern cryptography demands semantic security under explicit adversarial models, everyday visual masking relies on intuitive impressions: a Gaussian blur looks smeared, a mosaic grid looks chunky, a dark 95% or 98% marker looks black to the eye, a tight black rectangle hides every pixel underneath, and an exported PDF or cropped screenshot appears to discard hidden layers. Each assumption breaks down in deployed editors, document exporters, or messaging pipelines under elementary signal processing, typesetting geometry, or container forensics.</p>
    <p>This paper centers on comparative empirical evidence across editors, PDFs, and messaging workflows. We first define a conditional mutual-information accounting model and six controlled synthetic baselines on text and document fixtures (Sections 2–5), then measure deployed Linux utilities, pinned open-source codebases, 15 manual OS/messaging captures, social-platform JPEG/WebP re-encoding, and multi-font vector-versus-raster document corpora (Sections 6–8), before documenting a five-rule defensive workflow, our Schema v2.0 pre-publication screening auditor, and a separate synthetic defensive validation pilot (Sections 9–11).</p>

    <h2>2. Threat Model &amp; Formalism</h2>
    <p>Let <i>S</i> denote the discrete secret value(s) to be redacted, drawn from a finite candidate universe <i>U</i>, and let <i>C</i> denote the <em>explicitly permitted public context defined before export</em> (for example, the document template, intended public fields, and permitted metadata). Crucially, <i>C</i> is fixed prior to secret-dependent layout or typesetting so that we do not condition away layout side channels (such as surrounding glyph coordinates, line breaks, or redaction-box widths) that depend on <i>S</i>. Let <i>(S, C) ~ P(S, C)</i> follow a specified joint prior distribution, and let a redaction and export pipeline <i>R</i> map <i>(S, C)</i> (plus internal randomness <i>&omega;</i>) to the <em>full released artifact</em> <i>Y = R(S, C; &omega;)</i>, encompassing all exported pixels, vector operators, glyph positions, container chunks, metadata, and trailing bytes. Throughout this paper, Shannon entropy <i>H(&middot;)</i> and mutual information <i>I(&middot;)</i> are measured in <em>bits</em> (base-2 logarithms, <code>log<sub>2</sub></code>) [4].</p>
    <p><strong>Threat Model:</strong> Definition 1 models a computationally unbounded observer who knows the joint prior <i>P(S, C)</i>, the permitted context <i>C</i>, and the export mechanism <i>R</i>, and inspects the complete released byte stream <i>Y</i>. In our empirical experiments (Sections 3–8), we evaluate concrete operational attackers under explicitly stated priors (known monospace font and charset for blur and pixelation beam solvers; closed synthetic directories for width-oracle matching; file-format parsers for PDF and container forensics).</p>
    <div class="math-block">
      <b>Definition 1 (&epsilon;-Bounded Average Redaction Leakage):</b> Under a specified joint distribution <i>P(S, C)</i> and export pipeline <i>Y = R(S, C; &omega;)</i>, <i>R</i> has &epsilon;-bounded average leakage (in bits) about <i>S</i> given permitted context <i>C</i> iff the conditional mutual information satisfies <i>I(S; Y | C) = H(S | C) &minus; H(S | Y, C) &le; &epsilon;</i>, equivalently <i>H(S | Y, C) &ge; H(S | C) &minus; &epsilon;</i>.
    </div>
    <ul>
      <li><strong>Why <i>H(S)</i> cannot generally replace <i>H(S | C)</i>:</strong> Substituting marginal entropy <i>H(S)</i> for <i>H(S | C)</i> is valid only when <i>S</i> and <i>C</i> are independent (<i>I(S; C) = 0</i>). As a sanity check, suppose permitted context <i>C</i> already determines <i>S</i> (<i>H(S | C) = 0</i> while <i>H(S) &gt; 0</i>) and the exporter emits a constant artifact <i>Y = y<sub>0</sub></i> independent of <i>S</i>. Then <i>I(S; Y | C) = 0 &minus; 0 = 0 &le; &epsilon;</i> holds for every <i>&epsilon; &ge; 0</i>, whereas the incorrect inequality <i>H(S | Y, C) &ge; H(S) &minus; &epsilon;</i> becomes <i>0 &ge; H(S) &minus; &epsilon;</i> and fails for all <i>&epsilon; &lt; H(S)</i>.</li>
      <li><strong>Average, distribution-dependent quantity:</strong> <i>I(S; Y | C)</i> is an expectation over <i>(S, C, Y) ~ P(S, C, Y)</i>, not a worst-case per-document guarantee. Individual artifacts <i>(s, c, y)</i> can reveal more or less than <i>&epsilon;</i> bits, and changing <i>P(S, C)</i> changes <i>I(S; Y | C)</i>. Operational metrics in Sections 3–8 (PSNR, SSIM, ink-mask F1, character accuracy, exact-token accuracy, and tolerance-window candidate reduction) measure specific attacker objectives and are not universal estimators of <i>I(S; Y | C)</i>.</li>
      <li><strong>Data-processing inequality (DPI) and retained information:</strong> For a pipeline forming a Markov chain <i>S &rarr; X &rarr; Y</i> given <i>C</i>, the DPI (<i>I(S; Y | C) &le; I(S; X | C)</i>) supplies only an <em>upper bound</em> on retained information and never guarantees high retained information. High leakage occurs specifically when <i>S &mapsto; Y</i> (given <i>C</i>) remains injective or yields small equivalence classes on the secret's support despite 8-bit quantization, resampling, or compression. Even when <i>R</i> sets every pixel inside rectangle <i>B</i> to constant black, <i>I(S; Y | C)</i> remains nonzero if the geometry of <i>B</i> or surrounding glyph coordinates depend on <i>S</i>, or if unexcised bytes of <i>X</i> survive outside the rendered viewport.</li>
    </ul>

    <div class="fig-box span-all">
      <img src="{f1}" alt="Figure 1: Six Visual Redaction Attacks" />
      <div class="caption"><strong>Fig. 1.</strong> End-to-end visual comparison across all six synthetic redaction failure modes studied in Track 01: original synthetic fixture (left), naive "redacted" output (center), and mathematical/forensic reconstruction (right).</div>
    </div>

    <h2>3. Signal-Preserving Image Filters</h2>
    <h3>3.1 Polar Swirl Inversion</h3>
    <p>Continuous geometric swirl remaps polar coordinates within radius <i>R</i> via <i>&theta;' = &theta; + s(1 &minus; r/R)<sup>2</sup></i>. Because radius <i>r</i> is invariant under pure angular displacement, the continuous map is bijective with analytical inverse <i>s<sub>inv</sub> = &minus;s</i>. On discrete raster grids, bilinear resampling and 8-bit rounding are <em>not</em> lossless (reflected by exact-inverse PSNRs of 28.92–31.77 dB rather than &infin;), yet coarse structure and text legibility survive strongly. Even without knowing <i>s</i>, structured documents exhibit strong horizontal/vertical edge alignment when unswirled. We construct a dimensionless axis-alignment objective combining gradient orientation energy and line-projection variance:</p>
    <div class="math-block">
      J(ŝ) = E<sub>edge</sub>[(G<sub>x</sub><sup>2</sup> &minus; G<sub>y</sub><sup>2</sup>)<sup>2</sup> / ((G<sub>x</sub><sup>2</sup> + G<sub>y</sub><sup>2</sup>)<sup>2</sup> + &delta;)] + &lambda;(Var<sub>y</sub>(&mu;<sub>x</sub>) + Var<sub>x</sub>(&mu;<sub>y</sub>))
    </div>
    <p>Normalizing by <i>(G<sub>x</sub><sup>2</sup> + G<sub>y</sub><sup>2</sup>)<sup>2</sup></i> eliminates the zero-interpolation bias that would otherwise penalize <i>ŝ &ne; 0</i>. Using coarse grid search plus golden-section refinement, Table I shows blind estimation on 1 synthetic 640×320 card recovers <i>s</i> within &le;0.018 error and restores &ge;28.66 dB PSNR across 8 settings (<i>s &isin; [0.5, 4.0]</i>).</p>

    <div class="tbl-cap">Table I. Polar Swirl Exact vs. Blind Recovery (1 Synthetic 640×320 Card, 8 Settings)</div>
    <table>
      <thead><tr><th>True &theta;</th><th>Est &theta;̂</th><th>Swirl PSNR</th><th>Exact PSNR</th><th>Blind PSNR</th><th>Blind SSIM</th></tr></thead>
      <tbody>{swirl_rows}</tbody>
    </table>

    <h3>3.2 Gaussian Blur Deconvolution &amp; Known-Font Beam Search</h3>
    <p>Gaussian blur <i>Y = G<sub>&sigma;</sub> * X + &eta;</i> strongly attenuates high spatial frequencies below the 8-bit quantization floor, so general pixel-level blur inversion is ill-posed and not every blur is invertible. However, regularized Wiener deconvolution [1] and iterative Richardson–Lucy (RL) updates [2, 3] partially restore low-to-mid frequencies, and when an attacker knows the font, layout, charset (|&Sigma;|=37), and kernel, linearity of convolution over ink masks <i>I = &Sigma;<sub>p</sub> I<sub>p</sub>(c<sub>p</sub>)</i> yields <i>G<sub>&sigma;</sub> * I = &Sigma;<sub>p</sub> (G<sub>&sigma;</sub> * I<sub>p</sub>(c<sub>p</sub>))</i>.</p>
    <p>Precomputing blurred single-glyph templates and running left-to-right beam search (<i>W=12</i>) with expected future-character lookahead achieves 80/80 characters (100.0%, 10/10 exact tokens) across 10 randomized 8-character synthetic tokens (seed 42, reused across 9 &sigma; levels) up to <i>&sigma;=5.0 px</i>, retaining 76/80 characters (95.0%, 7/10 exact tokens) even at extreme <i>&sigma;=7.0 px</i> (Table II, Fig. 2a).</p>

    <div class="tbl-cap">Table II. Gaussian Blur Deconvolution &amp; Linear Beam Recovery (10 Reused 8-Char Tokens)</div>
    <table>
      <thead><tr><th>&sigma; (px)</th><th>Blur PSNR</th><th>Wiener PSNR</th><th>RL PSNR</th><th>Beam Char</th><th>Exact Token</th></tr></thead>
      <tbody>{blur_rows}</tbody>
    </table>

    <h3>3.3 Mosaic Pixelation &amp; Blind Grid Phase Recovery</h3>
    <p>Deterministic pixelation partitions the canvas along grid phase <i>(o<sub>x</sub>, o<sub>y</sub>)</i> and replaces each <i>b×b</i> cell with its arithmetic mean, an exact linear projection [6, 7]. Across 10 synthetic 8-character tokens (seed 99) rendered at 7 block sizes (70 rendered strips total, not 70 independent documents), computing 1D boundary jump profiles <i>|I[x+1]&minus;I[x]|</i> and picking the largest block size <i>b</i> whose interior jump energy ratio stays below <i>10<sup>&minus;3</sup></i> achieves blind detection of both <i>b</i> and arbitrary sub-block phases <i>(o<sub>x</sub>, o<sub>y</sub>)</i> on 70/70 strips. Vectorized block-sum beam search achieves 80/80 characters (10/10 tokens) up to <i>b=10 px</i> and 75/80 (93.75%, 8/10) at <i>b=14 px</i>, degrading smoothly to 60/80 (75.0%, 3/10) at <i>b=16 px</i> where single blocks merge multi-glyph strokes (Table III, Fig. 2b).</p>

    <div class="tbl-cap">Table III. Depix Mosaic Grid Detection &amp; Block-Matching Recovery (10 Reused Tokens × 7 Block Sizes)</div>
    <table>
      <thead><tr><th>Block b</th><th>Pix PSNR</th><th>Grid Det</th><th>Beam Char</th><th>Exact Token</th></tr></thead>
      <tbody>{pix_rows}</tbody>
    </table>

    <div class="fig-box span-all">
      <img src="{f2}" alt="Figure 2: Blur and Pixelation Curves" />
      <div class="caption"><strong>Fig. 2.</strong> (a) Gaussian blur PSNR recovery and known-font linear beam accuracy across &sigma; &isin; [1.0, 7.0] px (10 reused 8-char tokens, seed 42). (b) Blind grid phase detection and linear block-matching recovery across mosaic block sizes b &isin; [4, 16] px (10 reused 8-char tokens, seed 99).</div>
    </div>

    <h2>4. Overlay &amp; Typesetting Side-Channels</h2>
    <h3>4.1 PDF Content-Stream Overlays</h3>
    <p>Under the PDF 1.7 graphics model [11], drawing an opaque black rectangle (<code>re f</code>) over existing text operators leaves the underlying character stream intact. Auditing synthetic <code>reportlab</code> memos with <code>pypdf</code> content-stream parsing and bounding-box intersection detects and recovers 100% of hidden fields verbatim, whereas excising secret spans prior to rendering yields zero leaked tokens.</p>

    <h3>4.2 Translucent Alpha Highlighters &amp; The 8-Bit Quantization Cliff</h3>
    <p>Mobile markup brushes frequently composite dark ink at <i>&alpha; &lt; 1.0</i>. In 8-bit sRGB channels, background white (255) and black text (0) under black marker ink map to <i>round(255(1&minus;&alpha;))</i> and <i>0</i>. Whenever <i>&Delta; = round(255(1&minus;&alpha;)) &ge; 1</i> (which holds for all <i>&alpha; &le; 0.998</i>), linear contrast stretching followed by Otsu thresholding recovers the masked glyph mask cleanly. On 1 lossless synthetic fixture across 11 opacities, Table IV and Fig. 3 demonstrate 99.73% pixel-level binary match at 98% opacity (<i>&Delta;=5</i>), 99.14% at 99.7%, and 95.66% even at 99.8% opacity (<i>&Delta;=1</i>), dropping abruptly to unrecoverable (<i>&Delta;=0</i>) strictly at <i>&alpha;=1.0</i>.</p>

    <div class="tbl-cap">Table IV. 8-Bit Highlighter Contrast Leakage vs. Opacity &alpha; (1 Synthetic Fixture, 11 Opacities)</div>
    <table>
      <thead><tr><th>Opacity &alpha;</th><th>Surviving &Delta;</th><th>Recoverable</th><th>Otsu Binary Match</th></tr></thead>
      <tbody>{hl_rows}</tbody>
    </table>

    <div class="fig-box">
      <img src="{f3}" alt="Figure 3: Highlighter 8-bit Quantization Cliff" />
      <div class="caption"><strong>Fig. 3.</strong> Residual 8-bit dynamic range &Delta; and Otsu binary text match vs. highlighter opacity &alpha; on 1 lossless synthetic fixture (11 opacities), exposing the abrupt quantization cliff at &alpha; &ge; 99.8%.</div>
    </div>

    <h3>4.3 Flattened 100%-Opaque Black-Box Font-Width Oracle</h3>
    <p>Even when an image is properly flattened with strictly <i>#000000</i> pixels (<i>&alpha;=1.0, &Delta;=0</i>), a tight redaction box over proportional text (<code>LiberationSans</code>) leaks the exact rendered pixel width and FreeType kerning between the left and right surrounding anchor glyphs [8, 22]. Across <i>m=25</i> randomly sampled targets from a closed <i>N=500</i> synthetic directory (initial entropy <i>H<sub>0</sub> = log<sub>2</sub>(500) = 8.966 bits</i> under a uniform prior <i>P(S | C)</i>), let <i>k<sub>i</sub>(&tau;)</i> denote the count of directory entries whose rendered anchor gap matches target <i>i</i> within tolerance <i>&tau;</i>. Table V reports median match count, mean match count <i>k&#772;(&tau;)</i> (with mean elimination <i>(1 &minus; k&#772;/N) &times; 100%</i>), and the <em>sample mean of per-target log ratios</em> <i>&Delta;H&#770;<sub>mean</sub>(&tau;) = (1/m) &Sigma; log<sub>2</sub>(N / k<sub>i</sub>(&tau;))</i>. By Jensen's inequality, <i>&Delta;H&#770;<sub>mean</sub>(&tau;) &ge; log<sub>2</sub>(N / k&#772;(&tau;))</i> whenever <i>k<sub>i</sub></i> varies (at <i>&tau;=0 px</i>, <i>k&#772;=8.68</i> yields <code>log<sub>2</sub>(500/8.68)=5.85</code> bits vs. <i>&Delta;H&#770;<sub>mean</sub>=6.09</i> bits). Crucially, <i>&Delta;H&#770;<sub>mean</sub></i> estimates conditional mutual information only at exact matching (<i>&tau;=0</i>, a disjoint partition under a uniform closed-set prior); nonzero tolerances (<i>&tau; &isin; &#123;1,2,3&#125; px</i>) overlap and report <em>candidate-set reduction sensitivity</em> rather than exact Bayesian posterior entropy. Replacing tight variable boxes with a constant fixed-width bar wide enough for all 500 entries decouples trailing-glyph coordinates from <i>S</i>, retaining all 500 candidates (0.00 bits on this measured horizontal width channel under the uniform closed-set model; Fig. 4).</p>

    <div class="tbl-cap">Table V. Proportional-Font Width Oracle Over N=500 Identities (m=25 Targets, 22 pt)</div>
    <table>
      <thead><tr><th>Tol &tau;</th><th>Med k</th><th>Mean k&#772;</th><th>Eliminated</th><th>Mean log<sub>2</sub>(N/k<sub>i</sub>)</th><th>Fixed-Bar (Width Ch.)</th></tr></thead>
      <tbody>{fw_rows}</tbody>
    </table>

    <div class="fig-box span-all">
      <img src="{f4}" alt="Figure 4: Font Width Oracle Entropy" />
      <div class="caption"><strong>Fig. 4.</strong> Flattened 100%-opaque black-box width oracle over N=500 synthetic identities (m=25 targets) across tolerance &tau; &isin; [0, 3] px: (a) mean per-target log<sub>2</sub>(k<sub>i</sub>) remaining candidate-set bits and (b) log-scale candidate collapse vs. constant fixed-width bars on the measured width channel.</div>
    </div>

    <h2>5. Container Persistence: aCropalypse</h2>
    <p>Under CVE-2023-21036 [9], in-place cropping overwrites the original PNG from byte 0 without truncating the file descriptor, appending unparsed original <code>IDAT</code> chunks after the cropped image's <code>IEND</code> marker [10, 11]. By locating intact CRC-verified trailing <code>IDAT</code> fragments, bit-shifting across all 8 sub-byte alignments, and probing RFC 1951 dynamic Huffman block starts [10] with a pre-filled 32 KiB neutral LZ77 window while requiring genuine Adler-32 trailer termination (<i>4 &le; unused &le; 32</i>), we reconstruct the bottom portion of cropped screenshots.</p>
    <p>Table VI and Fig. 5 quantify a synthetic non-truncating crop simulation across six crop ratios on 1 textured 640×480 RGB screenshot (original size 209,712 bytes across seven 32 KiB <code>IDAT</code> chunks). Resynchronization exhibits a clean monotonic staircase governed by DEFLATE block boundaries: keeping 15%–25% recovers 73.75% (354/480 rows), 35% recovers 61.46% (295/480 rows, bottom MAE 1.95 levels), and 50% still recovers 38.54% (185/480 rows). Only at 65%–80% kept height does recovery narrow to the final 19-row trailing block (3.96%), where elevated MAE reflects vertical PNG <code>Up</code>/<code>Paeth</code> filter propagation from missing predecessor rows until subsequent <code>None</code>/<code>Sub</code> scanlines re-anchor pixels. Stripping all bytes strictly past the first valid <code>IEND</code> reduces leaked trailer bytes to zero.</p>

    <div class="tbl-cap">Table VI. Simulated aCropalypse Recovery Across 6 Crop Ratios (1 Synthetic 640×480 PNG)</div>
    <table>
      <thead><tr><th>Crop Keep</th><th>Crop Bytes</th><th>Trailing B</th><th>Rows</th><th>Rec %</th><th>MAE</th></tr></thead>
      <tbody>{acro_rows}</tbody>
    </table>

    <div class="fig-box">
      <img src="{f5}" alt="Figure 5: aCropalypse Recovery Curve" />
      <div class="caption"><strong>Fig. 5.</strong> Simulated aCropalypse recovery: recovered scanlines (%) and leaked trailing bytes past <code>IEND</code> across 6 crop ratios on 1 synthetic PNG.</div>
    </div>

    <h2>6. Real-World Toolchains &amp; Open-Source Code Audit</h2>
    <p>To distinguish synthetic behavior from production software, we separate evidence explicitly into four categories: (1) headless execution of 9 live imaging, office, browser, and PDF tools/libraries (Table VII), (2) static source inspection of 6 pinned open-source repositories (Table VIII), (3) beam attacks on Python reimplementations of three inspected OSS filters (Table IX), and (4) 15 manual captures from proprietary OS editors and live chat services (Table X).</p>

    <h3>6.1 Shipped Desktop Image Editors: Gamma &amp; Container Pitfalls</h3>
    <p>Executing ImageMagick 6.9.12 [12] directly reproduces 40/40 character recovery (100.0%, 5/5 tokens, seed 101) on blurred (<code>&sigma;=3,4</code>) and scaled (<code>b=6,8</code>) tokens, blind swirl inversion at <code>25.36 dB</code> PSNR (<code>2.424</code> vs. <code>2.443 rad</code>) on 1 480×480 card, and <code>99.81%</code> Otsu recovery on 1 95%-opaque draw rectangle (<code>&Delta;=12</code>). Cropping 1 fixture without <code>+repage</code> writes full source geometry into a PNG <code>caNv</code> virtual-canvas chunk flagged under <code>PNG_OFFS_CROP_OFFSET</code> (Table VII).</p>
    <p>GIMP 2.10.36 [13] via Script-Fu on 4 synthetic 8-character tokens (32 chars, seed 202) reveals an important pipeline discrepancy: GIMP computes both <code>gegl:pixelize</code> and translucent layer compositing in <em>linear RGB light</em> rather than uint8 sRGB. Naive sRGB Depix collapses to 6/32 characters ({gp['pixelize_8px']['naive_srgb_char_acc_pct']:.2f}%, 0/4 tokens) on 8×8 GIMP-pixelized strips, because linear averaging brightens half-ink cells by roughly 45 uint8 levels. Converting candidate templates through the IEC 61966-2-1 sRGB-to-linear transfer function prior to block summation restores <b>32/32 characters ({gp['pixelize_8px']['linear_light_char_acc_pct']:.1f}%, 4/4 exact tokens)</b>, matching 32/32 on <code>plug-in-gauss</code> 9 px. On 1 highlighter fixture, a 95%-opaque GIMP layer retains <code>&Delta;={gp['overlay_95_pct']['delta_levels']}</code> levels (5× brighter than sRGB blending) and yields {gp['overlay_95_pct']['binary_accuracy_pct']:.2f}% match accuracy.</p>

    <h3>6.2 Shipped Document Exporters &amp; PDF Processing Pipelines</h3>
    <p>On 1 synthetic memo containing 2 overlaid secrets per exporter, shipped LibreOffice Writer 24.2.7, Inkscape 1.2.2, Headless Chromium, Ghostscript 10.02.1 <code>-sDEVICE=pdfwrite</code> [21], <code>qpdf 11.9 --linearize</code>, and <code>pikepdf 10.18</code> each preserve 2/2 (100%) hidden tokens extractable via <code>pdftotext</code>, whereas Ghostscript <code>png16m</code> at 150 DPI reduces readable stream extraction to 0/2 (0.0%). Testing PyMuPDF 2.2 [20] across four redaction configurations on 1 dual-layer PDF isolates three subtle failure modes alongside one clean pipeline: <code>draw_rect</code> (Mode A) retains text and metadata; <code>apply_redactions(images=PDF_REDACT_IMAGE_NONE)</code> (Mode B) deletes vector text while leaving an unexcised embedded image XObject underneath the box; <code>saveIncr()</code> (Mode C) wipes the latest page revision while exposing prior text tokens in incremental history; and only full pixel-plus-vector redaction with XMP/metadata scrubbing and garbage collection (Mode D) produces zero auditor findings (Table VII).</p>

    <div class="span-all">
      <div class="tbl-cap">Table VII. Shipped Local Execution Matrix Across 9 Live Imaging, Office, Browser &amp; PDF Tools/Libraries</div>
      <table>
        <thead><tr><th>Tool &amp; Version</th><th>Operation / Flag</th><th>Sample / Target</th><th>Measured Result</th><th>Screening Outcome</th></tr></thead>
        <tbody>{live_tool_rows}</tbody>
      </table>
    </div>

    <p style="font-size:7.6pt;color:#475569;">*GIMP 100% overlay clears interior contrast (&Delta;=0) but still carries PNG <code>tEXt</code>/<code>iTXt</code> metadata until stripped.</p>

    <h3>6.3 Pinned Open-Source Source Inspection &amp; Reimplementation Attacks</h3>
    <p>Table VIII reports <em>static source-code inspection</em> pinned to exact source files, lines, and commits across six open-source projects. Both ShareX [15] (Skia linear downscale + nearest upscale at default <code>Amount=10</code>) and ksnip/kImageAnnotator [16] (a 4-pass separable forward/backward exponential moving-average IIR blur with <code>&alpha;=|factor&minus;21|</code> at default <code>factor=10</code>) implement linear spatial operators. PDF.js [17] annotators stack ink and highlight elements over unexcised PDF text streams. Conversely, Flameshot [14] defaults to <code>useInsecurePixelate=false</code>, filling cells with <code>std::mt19937(42)</code> normal noise mixed only along a 1-px outer border fringe, while <code>pdf-redact-tools</code> [18] rasterizes pages via ImageMagick and Dangerzone [19] isolates conversion inside an offline container before pixel re-encoding.</p>
    <p>Because ShareX (Windows/.NET) and ksnip (Qt GUI) were not run as compiled desktop executables in our Linux sandbox, Table IX and Fig. 6 evaluate <em>Python reimplementations</em> across 10 reused synthetic 8-character tokens (80 chars/setting, seed 303): beam decoding recovers <b>79/80 chars ({sh_map[10]['char_acc_pct']:.2f}%, 9/10 exact tokens)</b> on ShareX's default <code>pixelSize=10</code> and <b>66/80 chars ({ks_map[10]['char_acc_pct']:.2f}%, 3/10 exact tokens)</b> on ksnip's default <code>factor=10</code> (78/80, {ks_map[6]['char_acc_pct']:.1f}% at <code>factor=6</code>). On the Flameshot outer-fringe noise reimplementation, known-font matching drops to 3/80 chars ({fl_ctrl['char_acc_pct']:.2f}%, near 1/37=2.7% chance, 0/10 exact tokens).</p>

    <div class="span-all">
      <div class="tbl-cap">Table VIII. Pinned Open-Source Source-Code Inspection Across 6 Repositories</div>
      <table>
        <thead><tr><th>Tool</th><th>Pinned Commit</th><th>Source Location</th><th>Default Mechanism</th><th>Source-Audit Assessment</th></tr></thead>
        <tbody>{oss_repo_rows}</tbody>
      </table>
    </div>

    <div class="tbl-block">
      <div class="tbl-cap">Table IX. Python Reimplementation Attacks on Upstream OSS Filters (10 Reused 8-Char Tokens, 80 Chars/Row)</div>
      <table>
        <thead><tr><th>Reimplemented Algorithm</th><th>Parameters</th><th>Beam Char</th><th>Exact Tok</th></tr></thead>
        <tbody>{oss_attack_rows}</tbody>
      </table>
    </div>

    <div class="fig-box span-all">
      <img src="{f6}" alt="Figure 6: Real-World OSS Algorithm Attacks" />
      <div class="caption"><strong>Fig. 6.</strong> (a) Character recovery across shipped local tools (5 tokens on ImageMagick, 4 on GIMP) and Python reimplementations of pinned OSS algorithms (10 tokens, seed 303) vs. Flameshot's outer-fringe noise control; (b) Beam recovery sweep across ShareX <code>pixelSize</code> and ksnip 4-pass IIR <code>obfuscateFactor</code>.</div>
    </div>

    <h3>6.4 Manual Proprietary OS &amp; Messaging Platform Captures</h3>
    <p>To observe closed-source consumer tools alongside Linux utilities, we manually collected and audited 15 synthetic capture files across <b>5 platforms</b> and <b>9 distinct app/workflow pairings</b>: Windows (Snipping Tool, Photos, Microsoft Edge PDF), Android (Markup Pen, Photos Crop), iOS (Photos Markup Highlighter, Files PDF Markup), Discord (Desktop/Web, 4 probes), and WhatsApp (Standard Desktop/Web, 4 probes), summarized in Table X. Under the v1 automated auditor, 6/15 captures failed and 9/15 passed; separate targeted measurements showed width-oracle narrowing on 2 of those 9 captures and feathered edge luminance variation on 1 (leaving 6/15 with no observed defect under the tested probes). Because these 15 files form a targeted convenience set (1 capture per tested editor/probe workflow), they report descriptive counts only and do not establish a population false-negative rate or platform-wide recovery rate.</p>
    <p><strong>OS Editors &amp; PDF Annotation Evasion:</strong> From a 3-target synthetic memo template, both 1 Microsoft Edge PDF Draw capture (13,102 B) and 1 iOS Files PDF Markup capture (57,344 B) left every covered target intact verbatim underneath drawn strokes (1/1 covered under Edge <code>/Ink</code>; 2/2 covered under iOS Quartz <code>/Stamp</code> <code>/AP</code>; 3/3 template targets remained in full PDF text in both exports). Edge appended an incremental revision containing a PDF <code>/Ink</code> annotation plus the editor's local timezone offset, exact timestamp, and UUID. iOS Quartz PDFContext rewrote the file using a removable <code>/Subtype /Stamp</code> annotation carrying an empty color array (<code>/C=[]</code>), painting dark strokes solely inside an <code>/AP</code> appearance Form XObject alongside an <code>/AAPL:AKExtras</code> (<code>/PPK</code>) PencilKit blob; that empty color array initially bypassed our color-based check until we extended <code>redaction_audit.py</code> to render annotation <code>/AP</code> pixmaps. On raster images, the single tested Windows Photos PNG crop (34,275 B) and Android Photos JPEG crop (39,362 B) showed 0 trailing bytes and 0 EXIF thumbnails (no platform-wide patch claim inferred), and 1 capture of 3 overlapping iOS black highlighter passes saturated the stroke core (<code>median=0</code>) while leaving feathered endcap luminance variation (<code>max=36</code> left, <code>24</code> right; edge variation rather than proven text recovery). On 1 Windows Snipping Tool filled-shape capture (42,408 B PNG) and 1 freehand Android black pen capture (56,031 B JPEG), both produced opaque cores yet preserved exact surrounding glyphs (<code>129 px</code> anchor gap), retaining <b>28/1,000</b> exact-match candidates under a uniform prior over our <i>N=1,000</i> synthetic names (<code>log<sub>2</sub>(1000/28) &approx; 5.16</code> bits of exact-match candidate-set reduction, containing the true target); relaxing the window to <code>&plusmn;1 px</code> retains 62/1,000 candidates as a sensitivity check rather than an exact posterior entropy bound.</p>
    <p><strong>Live Chat Pipelines (Discord &amp; WhatsApp):</strong> Uploading our four pre-baked synthetic probes once each to Discord and WhatsApp Standard exposed a clear split between container hygiene and pixel retention on those tested uploads. Across all 4/4 container uploads (1 <em>aCropalypse</em> PNG with 143,118 trailing bytes and 1 EXIF-thumbnail JPEG per service), re-encoding stripped the trailer to 0 B and removed the 160×120 uncropped thumbnail/<code>UserComment</code>. Yet on 1 two-band highlighter probe uploaded once per service, Discord PNG delivery retained <b>100.0% / 94.3%</b> pixel-level Interior Ink F1 (95%/98% bands), and WhatsApp Standard JPEG transcoding (Skia <code>Q&approx;90</code>, <code>q0[0]=3</code>) retained <b>97.6%</b> (97.59%) / <b>89.3%</b> (89.33%) pixel-level Interior Ink F1. On 1 single 8×8 pixelated probe token (<code>K7M4-P9R2</code>, 9 characters, reused across both services), both Discord PNG and WhatsApp Standard JPEG preserved exact block intensities (<code>MSE=0.0</code>) and decoded 1/1 token (9/9 characters), because 8×8 mosaic cells coincided with JPEG's 8×8 DCT grid (zero AC energy).</p>

    <div class="span-all">
      <div class="tbl-cap">Table X. Manual Proprietary OS &amp; Messaging Platform Capture Matrix (15 Synthetic Captures, 5 Platforms, 9 Workflows)</div>
      <table>
        <thead><tr><th>Platform / App</th><th>Tested Workflow / Probe (n)</th><th>Export Output</th><th>Measured Forensic Result</th><th>Observed Outcome</th></tr></thead>
        <tbody>{device_cap_rows}</tbody>
      </table>
    </div>

    <h2>7. Lossy Compression &amp; Local Codec Resilience</h2>
    <p>To test codec effects systematically outside live chat servers, Table XI and Fig. 7 run <em>local Pillow codec experiments</em> across seven pipelines (PNG lossless, JPEG <code>Q=95</code> 4:4:4 and 4:2:0, JPEG <code>Q=85/75</code> 4:2:0, and WebP <code>Q=85/75</code>).</p>
    <p><strong>Highlighter Interior Ink F1 Shift:</strong> On 1 synthetic highlighter fixture swept across 8 opacities × 7 codecs (56 outputs), evaluating full marker rectangles under JPEG/WebP introduces false background-majority inflation (~80.3% pixel accuracy) from 8×8 DCT ringing along the outer box boundary even when interior text vanishes. Eroding the ROI by 6 px to isolate true stroke recovery (Interior Ink F1) exposes a clean quantization shift (Table XI, Fig. 7a): PNG retains <b>{hm_idx[(99.8,'png_lossless')]['ink_f1_pct']:.1f}% Ink F1</b> at &alpha;=99.8%, whereas all 6 JPEG and WebP codecs drop to <b>0.0% Ink F1</b> once <code>&alpha; &ge; 99.5%</code> wipes the 1-level interior signal. At <code>&alpha; = 99.0%</code>, the 6 lossy codecs retain <b>{hm_idx[(99.0,'webp_q75')]['ink_f1_pct']:.1f}%</b> (WebP Q=75) to <b>{hm_idx[(99.0,'jpeg_q95_444')]['ink_f1_pct']:.1f}%</b> (JPEG Q=95) Ink F1 (JPEG Q=75 spans <b>{hm_idx[(99.0,'jpeg_q75_420')]['ink_f1_pct']:.1f}%</b> at 99.0% up to <b>{hm_idx[(95.0,'jpeg_q75_420')]['ink_f1_pct']:.1f}%</b> at 95.0% and <b>{hm_idx[(80.0,'jpeg_q75_420')]['ink_f1_pct']:.1f}%</b> at 80.0%).</p>
    <p><strong>Filter Invariance &amp; Strict Grid Collapse:</strong> Across 10 reused 8-character tokens (seed 404), known-font beam deconvolution on blurred tokens remains invariant under lossy compression, scoring <b>80/80 chars (100.0%, 10/10 tokens)</b> up to <code>&sigma;=4.0 px</code> and 79/80 (98.75%, 9/10 tokens) at <code>&sigma;=5.0 px</code> across all 7 codecs (Fig. 7b). On 10 reused mosaiced tokens (seed 505), our strict zero-gradient grid detector collapses from 10/10 (PNG) to <b>0/10 (0.0%) across all 6 lossy codecs</b> for <code>b &ge; 6</code> because chroma subsampling and DCT quantization add micro-variation inside blocks. Replacing the zero-interior threshold with a compression-tolerant peak boundary-to-interior jump ratio restores <b>10/10 grid detection and 80/80 char (10/10 exact token) recovery</b> across all 7 codecs up to <code>b=10 px</code> (Fig. 7c). Finally, on 1 simulated crop PNG, while raw PNG passthrough preserves 142,409 trailing <em>aCropalypse</em> bytes, local re-encoding to fresh PNG (67,291 B), JPEG Q=85 (27,410 B), or WebP Q=85 (15,318 B) eliminates every post-EOF byte.</p>

    <div class="tbl-block">
      <div class="tbl-cap">Table XI. Local Pillow Highlighter Interior Ink F1 (%) Across 7 Codecs (1 Fixture, 6-px Eroded ROI)</div>
      <table>
        <thead><tr><th>Opacity &alpha;</th><th>PNG</th><th>JPEG 95 (4:4:4)</th><th>JPEG 85 (4:2:0)</th><th>JPEG 75 (4:2:0)</th><th>WebP 85</th><th>WebP 75</th></tr></thead>
        <tbody>{comp_hl_rows}</tbody>
      </table>
    </div>

    <div class="fig-box span-all">
      <img src="{f7}" alt="Figure 7: Compression Resilience Matrix" />
      <div class="caption"><strong>Fig. 7.</strong> Local Pillow codec experiments: (a) 6-px eroded Highlighter Interior Ink F1 heatmap across &alpha; and 7 codecs (1 fixture); (b) Gaussian blur beam accuracy invariance (10 tokens, seed 404); (c) Compression-tolerant Depix recovery across block sizes (10 tokens, seed 505).</div>
    </div>

    <h2>8. Multi-Font &amp; Multi-Entity Width Oracle (<i>N=1,000</i>)</h2>
    <p>We generalize the width oracle from Section 4.3 across 6 real system fonts (<code>Carlito</code>/Calibri-metric, <code>Caladea</code>/Cambria-metric, <code>Roboto</code>, <code>Liberation Sans</code>/Arial-metric, <code>Liberation Serif</code>/Times-metric, and <code>DejaVu Sans</code>) and 3 closed synthetic corpora of <i>N=1,000</i> records each (<code>H<sub>0</sub> = log<sub>2</sub>(1000) = 9.966 bits</code> under a uniform prior over each list): full names, <code>.example</code> email addresses, and date-plus-case identifiers (Table XII, Fig. 8). Across <i>m=30</i> randomly sampled targets per cell (seed 777), each bit value in Tables XII and XIII is the <em>mean per-target log ratio</em> <i>&Delta;H&#770;<sub>mean</sub>(&tau;) = (1/30) &Sigma; log<sub>2</sub>(1000/k<sub>i</sub>(&tau;))</i> alongside the arithmetic mean candidate count <i>k&#772;(&tau;)</i> in parentheses. By Jensen's inequality, <i>&Delta;H&#770;<sub>mean</sub>(&tau;) &ge; log<sub>2</sub>(1000/k&#772;(&tau;))</i> whenever <i>k<sub>i</sub></i> varies (for example, on <code>DejaVu Sans</code> Names PDF at <code>&plusmn;0.05 pt</code>, <i>k&#772;=2.97</i> yields <code>log<sub>2</sub>(1000/2.97)=8.40</code> bits vs. <i>&Delta;H&#770;<sub>mean</sub>=8.59</i> bits), and nonzero tolerances (<code>&plusmn;0.05 pt</code>, <code>&plusmn;0.25 pt</code>, <code>&plusmn;1 px</code>) report candidate-set reduction sensitivity rather than exact Bayesian mutual information. For vector PDFs, we render real multi-page documents at 11 pt in PyMuPDF, execute genuine <code>apply_redactions()</code>, and measure surviving <code>TJ</code> anchor glyph gaps directly from the redacted page dictionary.</p>
    <p>Two domain effects emerge cleanly from the 18 font-entity cells. First, sub-point vector PDF precision (<code>&plusmn;0.05 pt</code>) yields up to <b>8.59 mean log-ratio bits</b> (only 2.97–3.97 mean candidates surviving out of 1,000 on <code>DejaVu Sans</code>, <code>Caladea</code>, <code>Carlito</code>, and <code>Roboto</code> names/emails), exceeding 22 pt raster screenshots (<code>&plusmn;0 px</code>) by roughly 2 bits. On <code>Liberation Sans</code> and <code>Liberation Serif</code>, 2048-UPM integer design advances quantize most 11 pt glyph gaps onto coarser grid buckets, causing <code>&plusmn;0.05 pt</code> and <code>&plusmn;0.25 pt</code> tolerances to plateau near 6.16–6.46 bits. Second, sans-serif tabular numerals equalize widths across <code>dates_ids</code> on <code>Carlito</code>, <code>Roboto</code>, <code>Liberation Sans</code>, and <code>DejaVu Sans</code> (4.01–5.01 bits vector), whereas proportional figure spacing in <code>Caladea</code> retains <b>8.03 mean log-ratio bits</b> (4.40 mean matches). Table XIII and Fig. 8b confirm monotonic raster leakage growth from 11 pt (5.40–5.51 bits at <code>&plusmn;0 px</code>) to 22 pt (6.34–6.41 bits). Constant fixed-width bars wide enough for all <i>N=1,000</i> entries eliminate leakage on the measured horizontal width channel across all 18 cells (1,000 matches, <b>0.00 bits</b> on that channel under the uniform closed-set model; other channels such as line breaks or context are outside this width test).</p>

    <div class="span-all">
      <div class="tbl-cap">Table XII. Multi-Font × Multi-Entity Width Oracle (N=1,000, m=30 Targets; Mean log<sub>2</sub>(1000/k<sub>i</sub>) Bits &amp; Mean Matches k&#772;)</div>
      <table>
        <thead><tr><th>Font Family</th><th>Entity</th><th>PDF 11pt (&plusmn;0.05pt)</th><th>PDF 11pt (&plusmn;0.25pt)</th><th>PNG 22pt (&plusmn;0px)</th><th>PNG 22pt (&plusmn;1px)</th><th>Fixed-Bar (Width Ch.)</th></tr></thead>
        <tbody>{mf_rows}</tbody>
      </table>
    </div>

    <div class="tbl-block">
      <div class="tbl-cap">Table XIII. Raster Font-Size Sensitivity (11–22 pt, N=1,000 Names, m=30 Targets; Mean log<sub>2</sub>(1000/k<sub>i</sub>) Bits)</div>
      <table>
        <thead><tr><th>Size</th><th>Carlito Elim</th><th>Carlito &plusmn;0px</th><th>Carlito &plusmn;1px</th><th>Roboto Elim</th><th>Roboto &plusmn;0px</th><th>Roboto &plusmn;1px</th></tr></thead>
        <tbody>{size_rows}</tbody>
      </table>
    </div>

    <div class="fig-box span-all">
      <img src="{f8}" alt="Figure 8: Multi-Font Corpus Width Leakage" />
      <div class="caption"><strong>Fig. 8.</strong> (a) Mean per-target log-ratio bits across 3 closed corpora (N=1,000, m=30) for 6 system fonts comparing vector PDF 11 pt vs. raster PNG 22 pt against constant fixed-width bars on the measured width channel; (b) Monotonic raster leakage sensitivity across 11–22 pt on Carlito and Roboto.</div>
    </div>

    <h2>9. Evolution: Five-Rule Defensive Workflow &amp; Pre-Publication Screening</h2>
    <p>To mitigate the failure modes measured in Sections 3–8, workflows should enforce five engineering controls alongside manual review of the final exported file:</p>
    <ul>
      <li><strong>R1: Excise, Never Filter.</strong> Replace sensitive pixels with uniform opaque color or fresh CSPRNG noise over padded bounds; prohibit blur, pixelation, linear-light mosaics, IIR filters, and geometric warps.</li>
      <li><strong>R2: Enforce 100% Alpha &amp; Constant-Width Bars.</strong> Eliminate translucent brushes across sRGB and linear-RGB stacks; mask proportional text using full-line or constant-width bars so trailing glyph coordinates do not vary with secret width.</li>
      <li><strong>R3: Strip PDF Text, Image XObjects &amp; History.</strong> Physically remove vector spans, overlapping embedded images (<code>PDF_REDACT_IMAGE_PIXELS</code>), XMP/Info metadata, and incremental history rather than drawing boxes, PencilKit stamps, or incremental ink annotations.</li>
      <li><strong>R4: Fresh-Buffer Container Re-encoding.</strong> Serialize cropped or redacted PNG, JPEG, and WebP artifacts into clean buffers, stripping <code>oFFs</code>/<code>caNv</code> virtual-canvas geometry, EXIF/XMP chunks, and all post-EOF bytes.</li>
      <li><strong>R5: Automated Pre-Publication Screening.</strong> Run our expanded <code>redaction_audit.py</code> CLI (Schema v2.0) as a pre-publication screening step covering PNG <code>IEND</code>/<code>oFFs</code>/<code>caNv</code>, JPEG <code>EOI</code>/EXIF, WebP RIFF trailers/XMP, residual linear-light dark-box contrast (<code>&Delta; &le; 80</code>), compression-aware mosaic periodicity, PDF vector and <code>/AP</code> appearance-stream annotation overlays, incremental revisions, embedded XObjects, and unstripped metadata.</li>
    </ul>
    <h3>9.1 Auditor Reporting Contract &amp; Scope of Guarantees</h3>
    <p>In <code>redaction_audit.py</code> Schema v2.0 (<code>POLICY_VERSION = 2.1.0</code>), the auditor deliberately omits any blanket <code>safe_to_publish</code> boolean. Each report separates <code>findings_outcome</code> (<code>no_findings</code> vs. <code>findings_detected</code>), <code>coverage_outcome</code> (<code>complete</code> vs. <code>incomplete</code>), per-check statuses (<code>completed</code>, <code>not_applicable</code>, <code>skipped</code>, <code>unsupported</code>, <code>failed</code>), blocking findings vs. advisory warnings, explicit <code>coverage.unverified_risks</code>, and CI exit codes (<code>0</code> non-blocked with complete required coverage, <code>1</code> blocked by findings, <code>2</code> input/CLI error, <code>3</code> blocked by incomplete required coverage, <code>4</code> both findings and incomplete coverage).</p>
    <p>Neither these five rules nor <code>redaction_audit.py</code> proves or certifies an information-theoretic <i>&epsilon;</i> bound from Definition 1 on an arbitrary document. Exit code <code>0</code> rules out only the checked structural, pixel, and container defects; proportional-font width side channels, feathered stroke edges, arbitrary blur/warp filters, and surrounding contextual clues remain unverified without human visual inspection of the final shared artifact.</p>

    <h3>9.2 Post-v1.0.1 Synthetic Defensive Validation Pilots</h3>
    <p>Separate from the historical <code>v1.0.1-track01</code> benchmarks in Tables I–XIII, we executed two sequential synthetic-only pilots (<code>defensive_validation/PROTOCOL.md</code>) enforcing strict template/workflow disjointness and policy freezing (Table XIV). In Pilot 1 (<code>v1.0.0-pilot</code>, frozen policy <code>v2.0.0</code>, <code>validation_results_v1.json</code>), RQ1 heldout pairs were <b>4/4</b> clean across all 5 axes (6/6 incl. two repeated invoice variants; 1/1 tight-box negative divergence), and RQ2 blocked <b>5/5</b> in-scope unsafe and <b>3/3</b> incomplete/unsupported inputs with <b>0/6</b> clean-control false alarms, while exposing a <b>1/5</b> blocking false alarm on a dark slate PDF callout sidebar containing white text (<code>PDF_TEXT_UNDER_OVERLAY</code>). Preserving <code>validation_results_v1.json</code> untouched, we bumped <code>POLICY_VERSION</code> to <code>2.1.0</code> so static vector dark drawings exempt overlapping words only when spans declare light luminance (<code>&ge;0.55</code>) <em>and</em> rendered 144 DPI pixels confirm visible bright glyphs over dark fill (never exempting annotations or dark boxes drawn over white text). On a fresh 100%-disjoint Pilot 2 holdout (<code>v1.1.0-pilot</code>, <code>validation_results_v2.json</code>), RQ1 remained <b>4/4</b> clean (1/1 negative divergence), RQ2 blocked <b>6/6</b> in-scope unsafe exports (including adversarial white-text-under-black-box, black-on-black, and dark-annotation-over-white-text PDFs) and <b>3/3</b> incomplete/unsupported inputs, emitted <b>0/5</b> clean-control false alarms, and reached <b>0/6</b> blocking false alarms on benign dark graphics (5/6 clean across three unseen light-on-dark PDF designs plus dark UI/footer rasters; 1/6 advisory warning on dark chart bars). Both pilots are small and synthetic; they do not prove universal safety or a population false-alarm rate on wild documents, and 5 external platform experiments remain pending.</p>

    <div class="tbl-block">
      <div class="tbl-cap">Table XIV. Separate Post-v1.0.1 Defensive Validation Pilots (v2.0.0 Initial vs. v2.1.0 Fresh Disjoint Holdout)</div>
      <table>
        <thead><tr><th>Holdout Category (Suite / Policy)</th><th>Metric</th><th>Observed</th><th>95% CI</th></tr></thead>
        <tbody>{pilot_rows}</tbody>
      </table>
    </div>

    <h2>10. Related Work, Threats to Validity &amp; Scope</h2>
    <p><strong>Relation to Prior Work:</strong> Each underlying attack class builds on established literature. Lopresti &amp; Spitz [22] analyzed character- and word-width narrowing under redaction boxes and proposed constant-size and reflow countermeasures. Hill et al. [6] introduced HMM recovery for mosaiced and blurred text; Mellema [7] released <em>Depix</em> for linear box-filter matching on pixelated screenshots; Bland et al. [8] quantified glyph-position and horizontal-shift leakage across PDF redaction tools; and Buchanan [9] documented <em>aCropalypse</em> (CVE-2023-21036, discovered jointly with Simon Aarons after an earlier August 2022 report by Lucy Phipps, and mirrored in Windows Snipping Tool CVE-2023-28303). Rather than claiming priority over these attack classes or proving new cryptographic bounds, this study contributes a unified comparative measurement across 9 shipped desktop/PDF tools, 6 pinned open-source codebases, 15 manual OS/messaging captures, local JPEG/WebP codecs, and 6-font vector-versus-raster corpora, paired with an open Schema v2.0 pre-publication screening auditor and a separate synthetic defensive validation pilot.</p>
    <p><strong>Threats to Validity &amp; Reproducibility:</strong> Three scope boundaries apply by design. First, every filter and side-channel experiment targets synthetic text, credentials, and document cards; these results do not establish photographic face-identification recovery. Second, known-font deconvolution and Depix assume candidate charset and font priors, and lossy compression thresholds depend on stroke width. Third, our proprietary capture matrix reflects tested versions of Windows, Android, iOS, Discord, and WhatsApp (Standard); because closed apps update codecs and markup stacks silently, we keep the open <code>device_captures/</code> calibration suite and probe generator available so reviewers or teams can re-audit new releases or additional apps (such as macOS Preview, Slack, or Telegram) under identical rules. {'All scripts, corpora, captures, and benchmark artifacts accompany this anonymized submission.' if anonymous else 'All scripts, corpora, captures, and benchmark artifacts ship inside Track 01 of <code>github.com/nighthawkk/nothing-is-safe</code>.'} Every measurement uses strictly synthetic data (dummy tokens and RFC 2606 <code>.example</code> identifiers).</p>

    <h2>11. Conclusion</h2>
    <p>Visual illegibility fails across real-world imaging editors, mobile and desktop markup apps, open-source annotators, live chat pipelines, and proportional fonts alike. Comparative measurements across editors, PDFs, and messaging workflows show that structural overlays, linear-light filters, lossy-surviving low-frequency signals, and proportional-font widths routinely outlive naive masking. Pairing structured excision workflows with a pre-publication screening auditor that separates findings, check coverage, and unverified risks gives teams a clearer basis for manual review than opaque pass/fail badges.</p>

    <h2>References</h2>
    <ol class="refs">
      <li>N. Wiener, <em>Extrapolation, Interpolation, and Smoothing of Stationary Time Series</em>. Technology Press of MIT and John Wiley &amp; Sons, 1949.</li>
      <li>W. H. Richardson, "Bayesian-based iterative method of image restoration," <em>J. Opt. Soc. Am.</em>, vol. 62, no. 1, pp. 55–59, 1972. DOI: 10.1364/JOSA.62.000055.</li>
      <li>L. B. Lucy, "An iterative technique for the rectification of observed distributions," <em>Astron. J.</em>, vol. 79, no. 6, pp. 745–754, 1974.</li>
      <li>C. E. Shannon, "A mathematical theory of communication," <em>Bell Syst. Tech. J.</em>, vol. 27, no. 3, pp. 379–423, 1948.</li>
      <li>Z. Wang, A. C. Bovik, H. R. Sheikh, and E. P. Simoncelli, "Image quality assessment: from error visibility to structural similarity," <em>IEEE Trans. Image Process.</em>, vol. 13, no. 4, pp. 600–612, 2004.</li>
      <li>S. Hill, Z. Zhou, L. Saul, and H. Shacham, "On the (in)effectiveness of mosaicing and blurring as tools for document redaction," <em>PoPETs</em>, vol. 2016, no. 4, pp. 403–417, 2016. DOI: 10.1515/popets-2016-0047.</li>
      <li>S. Mellema, "Depix: A PoC for a technique to recover plaintext from pixelized screenshots," GitHub (spipm/Depixelization_poc), 2020.</li>
      <li>M. Bland, A. Iyer, and K. Levchenko, "Story beyond the eye: Glyph positions break PDF text redaction," <em>PoPETs</em>, vol. 2023, no. 3, pp. 43–61, 2023. DOI: 10.56553/popets-2023-0069.</li>
      <li>D. Buchanan, "Exploiting aCropalypse: Recovering truncated PNGs," Technical blog post (CVE-2023-21036, discovered jointly with S. Aarons), Mar. 2023.</li>
      <li>L. P. Deutsch, "DEFLATE compressed data format specification version 1.3," IETF RFC 1951, May 1996.</li>
      <li>ISO/IEC 15948:2004 (PNG) &amp; ISO 32000-1:2008 (PDF 1.7) International Standards.</li>
      <li>ImageMagick Studio LLC, "ImageMagick Image Processing Utilities (v6.9.12-98)," accessed Dec. 2026.</li>
      <li>The GIMP Development Team, "GNU Image Manipulation Program (v2.10.36) Script-Fu and GEGL Reference," accessed Dec. 2026.</li>
      <li>Flameshot Contributors, "Flameshot PixelateTool and MarkerTool (commit b7919345, 2026-12-16)," GitHub, 2026.</li>
      <li>ShareX Team, "ShareX ImageEditor Effect Annotations (commit 9a806cad, 2026-11-30)," GitHub, 2026.</li>
      <li>D. Porobic and ksnip Contributors, "kImageAnnotator AnnotationPixelate and ImageBlurrer (commit 4bd6c3af, 2026-12-15)," GitHub, 2026.</li>
      <li>Mozilla Foundation, "PDF.js Display Annotation Editor Layer (commit 79cabe36, 2026-12-15)," GitHub, 2026.</li>
      <li>M. Lee and First Look Media, "pdf-redact-tools: Rasterized PDF Redaction Pipeline (commit e407942f, 2020-05-05)," GitHub, 2020.</li>
      <li>Freedom of the Press Foundation, "Dangerzone: Sandboxed Document-to-Pixels Sanitization (commit 8ad2d42f, 2026-12-09)," GitHub, 2026.</li>
      <li>Artifex Software Inc., "PyMuPDF and MuPDF Redaction API Documentation (v2.2)," accessed Dec. 2026.</li>
      <li>Artifex Software Inc., "Ghostscript PDF Output Device Reference (v10.02.1)," accessed Dec. 2026.</li>
      <li>D. Lopresti and A. L. Spitz, "Information leakage through document redaction: Attacks and countermeasures," <em>Document Recognition and Retrieval XII (Proc. SPIE 5676)</em>, pp. 183–190, Jan. 2005.</li>
    </ol>
  </div>
</body>
</html>"""


def _sanitize_pdf_metadata(pdf_path: Path, anonymous: bool) -> None:
    """Scrub Chromium producer/timestamps and (for anonymous builds) all identifying Info/XMP metadata."""
    tmp_path = pdf_path.with_suffix(".clean.tmp.pdf")
    title = "The Illusion of Visual Erasure: What Survives Redaction Across Editors, PDFs, and Messaging Apps"
    with pymupdf.open(str(pdf_path)) as doc:
        doc.set_metadata({})
        if anonymous:
            doc.set_metadata({"title": title})
        else:
            doc.set_metadata(
                {
                    "title": title,
                    "author": "Aman Kumar (@nighthawkk)",
                    "subject": "Track 01: Visual and Document Redaction",
                    "keywords": "Visual Redaction, Deconvolution, Depix, PDF Security, Side-Channel Leakage, Lossy Compression, aCropalypse",
                    "creator": "Track 01 build_pdf.py",
                }
            )
        try:
            doc.del_xml_metadata()
        except Exception:
            pass
        info_ref = doc.xref_get_key(-1, "Info")
        if info_ref[0] == "xref":
            info_xref = int(info_ref[1].split()[0])
            for key in ("CreationDate", "ModDate", "Producer"):
                doc.xref_set_key(info_xref, key, "null")
            if anonymous:
                for key in ("Author", "Subject", "Keywords", "Creator"):
                    doc.xref_set_key(info_xref, key, "null")
        doc.save(str(tmp_path), garbage=4, deflate=True)
    tmp_path.replace(pdf_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Track 01 research paper PDF.")
    parser.add_argument(
        "--anonymous",
        action="store_true",
        help="Emit double-blind anonymized PDF (paper_anonymous.pdf) scrubbing author, repo, and PDF metadata.",
    )
    args = parser.parse_args()
    out_pdf = ANON_PDF if args.anonymous else OUT_PDF

    res = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    rw = json.loads(REALWORLD_JSON.read_text(encoding="utf-8"))
    val = json.loads(VALIDATION_JSON.read_text(encoding="utf-8"))
    val2 = json.loads(VALIDATION_V2_JSON.read_text(encoding="utf-8"))
    html = build_html(res, rw, val=val, val2=val2, anonymous=args.anonymous)
    header_right = "Visual Redaction Study · Double-Blind Review" if args.anonymous else "Nothing Is Safe · Track 01"
    footer_left = "Anonymous Submission · Double-Blind Review Draft" if args.anonymous else "Aman Kumar (@nighthawkk) · Independent Security Research"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.set_content(html, wait_until="load")
        page.pdf(
            path=str(out_pdf),
            format="Letter",
            margin={"top": "0.62in", "bottom": "0.65in", "left": "0.58in", "right": "0.58in"},
            display_header_footer=True,
            header_template=(
                '<div style="width:100%;font-size:7pt;font-family:DejaVu Sans,sans-serif;color:#64748b;'
                'padding:0 0.58in;display:flex;justify-content:space-between;">'
                '<span>The Illusion of Visual Erasure</span>'
                f'<span>{header_right}</span></div>'
            ),
            footer_template=(
                '<div style="width:100%;font-size:7.5pt;font-family:DejaVu Sans,sans-serif;color:#475569;'
                'padding:0 0.58in;display:flex;justify-content:space-between;">'
                f'<span>{footer_left}</span>'
                '<span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span></div>'
            ),
            print_background=True,
        )
        browser.close()
    _sanitize_pdf_metadata(out_pdf, anonymous=args.anonymous)
    print(f"Generated {out_pdf} ({out_pdf.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
