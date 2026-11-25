#!/usr/bin/env python3
# ==============================================================================
# diff_visual_snapshots.py - Automated A/B Visual Regression & Layout Shift Diff
# Part of process-task skill (Antigravity Customization)
# Usage: ./scripts/visual/diff_visual_snapshots.py <BASELINE_IMG> <CANDIDATE_IMG> [OPTIONS]
# Example: ./scripts/visual/diff_visual_snapshots.py baseline.png candidate.png --side-by-side sbs.png --output-diff diff.png
# ==============================================================================

import argparse
import datetime
import json
import os
import sys

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def normalize_images(img1, img2):
    w1, h1 = img1.size
    w2, h2 = img2.size

    max_w = max(w1, w2)
    max_h = max(h1, h2)

    norm1 = Image.new("RGB", (max_w, max_h), color=(255, 255, 255))
    norm2 = Image.new("RGB", (max_w, max_h), color=(255, 255, 255))

    norm1.paste(img1, (0, 0))
    norm2.paste(img2, (0, 0))

    return norm1, norm2, (w1, h1), (w2, h2)


def generate_diff_overlay(norm1, norm2, diff_gray):
    # Create semi-transparent highlight overlay
    w, h = norm2.size
    highlight = norm2.copy().convert("RGBA")

    # Magenta highlight for changed pixels
    diff_data = diff_gray.getdata()
    highlight_pixels = []

    for idx, val in enumerate(diff_data):
        if val > 15:  # Tolerance threshold for sub-pixel anti-aliasing
            highlight_pixels.append((255, 0, 128, 220))  # Vivid magenta
        else:
            orig = highlight.getpixel((idx % w, idx // w))
            # Dim unchanged background slightly
            highlight_pixels.append((int(orig[0] * 0.7), int(orig[1] * 0.7), int(orig[2] * 0.7), 255))

    diff_img = Image.new("RGBA", (w, h))
    diff_img.putdata(highlight_pixels)
    return diff_img.convert("RGB")


def create_side_by_side(baseline, diff_img, candidate):
    w, h = baseline.size
    header_height = 40
    total_w = w * 3 + 40  # 20px padding between images
    total_h = h + header_height + 20

    sbs = Image.new("RGB", (total_w, total_h), color=(245, 247, 250))
    draw = ImageDraw.Draw(sbs)

    # Paste images
    sbs.paste(baseline, (10, header_height + 10))
    sbs.paste(diff_img, (w + 20, header_height + 10))
    sbs.paste(candidate, (w * 2 + 30, header_height + 10))

    # Add Header Labels
    draw.rectangle([10, 10, w + 10, header_height], fill=(50, 60, 75))
    draw.text((20, 18), "BEFORE (Baseline / Production)", fill=(255, 255, 255))

    draw.rectangle([w + 20, 10, w * 2 + 20, header_height], fill=(180, 20, 80))
    draw.text((w + 30, 18), "VISUAL DIFFERENCE (Shifts Highlighted)", fill=(255, 255, 255))

    draw.rectangle([w * 2 + 30, 10, w * 3 + 30, header_height], fill=(30, 110, 60))
    draw.text((w * 2 + 40, 18), "AFTER (Working / Preview)", fill=(255, 255, 255))

    return sbs


def main():
    if not HAS_PIL:
        print("Error: Pillow (PIL) is required for visual diffing. Install with `pip install Pillow`.", file=sys.stderr)
        sys.exit(1)

    parser = argparse.ArgumentParser(description="Automated A/B Visual Regression & Diff Generator")
    parser.add_argument("baseline", help="Path to baseline screenshot (Before / Production)")
    parser.add_argument("candidate", help="Path to candidate screenshot (After / Preview)")
    parser.add_argument("--output-diff", help="Path to save visual diff highlight image")
    parser.add_argument("--side-by-side", help="Path to save 3-panel comparison image")
    parser.add_argument("--threshold", type=float, default=1.0, help="Max allowed diff percentage (default: 1.0%)")
    parser.add_argument("--json", action="store_true", help="Output pure JSON receipt")

    args = parser.parse_args()

    if not os.path.exists(args.baseline):
        print(f"Error: Baseline image not found: {args.baseline}", file=sys.stderr)
        sys.exit(1)
    if not os.path.exists(args.candidate):
        print(f"Error: Candidate image not found: {args.candidate}", file=sys.stderr)
        sys.exit(1)

    img1 = Image.open(args.baseline).convert("RGB")
    img2 = Image.open(args.candidate).convert("RGB")

    norm1, norm2, size1, size2 = normalize_images(img1, img2)
    w, h = norm1.size
    total_pixels = w * h

    # Compute difference
    diff = ImageChops.difference(norm1, norm2)
    diff_gray = diff.convert("L")
    bbox = diff.getbbox()

    # Count changed pixels (filtering sub-pixel noise < 15)
    non_zero = sum(1 for p in diff_gray.getdata() if p > 15)
    diff_percent = round((non_zero / total_pixels) * 100, 3)

    height_delta = size2[1] - size1[1]
    width_delta = size2[0] - size1[0]

    has_diff = non_zero > 0
    passed = diff_percent <= args.threshold
    verdict = "PASS" if passed else "SHIFT_DETECTED"

    diff_img = None
    if args.output_diff or args.side_by_side:
        diff_img = generate_diff_overlay(norm1, norm2, diff_gray)
        if args.output_diff:
            os.makedirs(os.path.dirname(os.path.abspath(args.output_diff)) or ".", exist_ok=True)
            diff_img.save(args.output_diff)

    if args.side_by_side and diff_img:
        sbs_img = create_side_by_side(norm1, diff_img, norm2)
        os.makedirs(os.path.dirname(os.path.abspath(args.side_by_side)) or ".", exist_ok=True)
        sbs_img.save(args.side_by_side)

    receipt = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "baseline_image": args.baseline,
        "candidate_image": args.candidate,
        "baseline_size": {"width": size1[0], "height": size1[1]},
        "candidate_size": {"width": size2[0], "height": size2[1]},
        "dimension_delta": {"width_delta": width_delta, "height_delta": height_delta},
        "diff_metrics": {
            "total_pixels": total_pixels,
            "changed_pixels": non_zero,
            "diff_percent": diff_percent,
            "bounding_box": bbox,
            "threshold_percent": args.threshold
        },
        "verdict": verdict
    }

    if args.json:
        print(json.dumps(receipt, indent=2))
        sys.exit(0 if passed else 1)

    print(f"=== A/B VISUAL REGRESSION AUDIT: [{verdict}] ===")
    print(f"Baseline  : {args.baseline} ({size1[0]}x{size1[1]})")
    print(f"Candidate : {args.candidate} ({size2[0]}x{size2[1]})")
    if height_delta != 0 or width_delta != 0:
        print(f"Dimension : Height Delta: {height_delta:+}px | Width Delta: {width_delta:+}px")
    print(f"Mismatch  : {non_zero:,} pixels ({diff_percent}%) | Threshold: {args.threshold}%\n")

    if bbox:
        print(f"Diff Bounding Box: X:[{bbox[0]}..{bbox[2]}] Y:[{bbox[1]}..{bbox[3]}]")

    if args.output_diff:
        print(f"Diff Highlight Image : {args.output_diff}")
    if args.side_by_side:
        print(f"Side-by-Side View    : {args.side_by_side}")

    if not passed:
        print(f"\n=> Warning: Visual change ({diff_percent}%) exceeds threshold ({args.threshold}%). Review diff map.")
        sys.exit(1)
    else:
        print("\n=> Visual comparison within acceptable tolerance.")
        sys.exit(0)


if __name__ == "__main__":
    main()
