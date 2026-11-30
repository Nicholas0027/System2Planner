"""Page rendering and vector extraction for reading figures in a paper.

  ./fig render  PDF PAGE OUT.png [--dpi 200] [--clip X0 Y0 X1 Y1]
  ./fig vectors PDF PAGE OUT.json
  ./fig text    PDF PAGE

Pages are numbered from 1. Coordinates are PDF points with the origin at the top left,
the same frame for drawings, text boxes and clips.
"""

from __future__ import annotations

import argparse
import json
import sys

import pymupdf


def render(pdf, page, out, dpi=200, clip=None):
    document = pymupdf.open(pdf)
    rectangle = pymupdf.Rect(*clip) if clip else None
    document[page - 1].get_pixmap(dpi=dpi, clip=rectangle).save(out)
    return out


def vectors(pdf, page):
    """Vector paths and text spans of one page.

    Each path lists its stroke colour, width and the polyline through its segments, so
    a plotted curve appears as one or more paths with many points.
    """
    sheet = pymupdf.open(pdf)[page - 1]
    paths = []
    for index, drawing in enumerate(sheet.get_drawings()):
        points = []
        for item in drawing["items"]:
            kind = item[0]
            if kind == "l":
                segment = [item[1], item[2]]
            elif kind == "c":
                segment = [item[1], item[4]]
            elif kind == "re":
                r = item[1]
                segment = [r.tl, r.tr, r.br, r.bl, r.tl]
            elif kind == "qu":
                q = item[1]
                segment = [q.ul, q.ur, q.lr, q.ll, q.ul]
            else:
                continue
            for point in segment:
                xy = [round(point.x, 3), round(point.y, 3)]
                if not points or points[-1] != xy:
                    points.append(xy)
        if points:
            rect = drawing["rect"]
            paths.append({
                "id": index, "color": drawing.get("color"), "fill": drawing.get("fill"),
                "width": drawing.get("width"), "dashes": drawing.get("dashes"),
                "bbox": [round(v, 2) for v in (rect.x0, rect.y0, rect.x1, rect.y1)],
                "n_points": len(points), "points": points})
    texts = []
    for block in sheet.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                if span["text"].strip():
                    texts.append({"text": span["text"].strip(), "size": round(span["size"], 1),
                                  "bbox": [round(v, 2) for v in span["bbox"]]})
    return {"page": page, "page_size": [sheet.rect.width, sheet.rect.height],
            "n_images": len(sheet.get_images()), "paths": paths, "texts": texts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    r = sub.add_parser("render")
    r.add_argument("pdf"); r.add_argument("page", type=int); r.add_argument("out")
    r.add_argument("--dpi", type=int, default=200)
    r.add_argument("--clip", type=float, nargs=4)
    v = sub.add_parser("vectors")
    v.add_argument("pdf"); v.add_argument("page", type=int); v.add_argument("out")
    t = sub.add_parser("text")
    t.add_argument("pdf"); t.add_argument("page", type=int)
    args = parser.parse_args(argv)
    if args.command == "render":
        print(render(args.pdf, args.page, args.out, args.dpi, args.clip))
    elif args.command == "vectors":
        data = vectors(args.pdf, args.page)
        with open(args.out, "w", encoding="utf-8") as file:
            json.dump(data, file)
        print(f"{len(data['paths'])} paths, {len(data['texts'])} text spans, "
              f"{data['n_images']} images -> {args.out}")
    else:
        print(pymupdf.open(args.pdf)[args.page - 1].get_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
