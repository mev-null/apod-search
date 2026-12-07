"""Render the AWS deployment architecture of apod-search.

Every box, icon, arrow and label is placed at explicit coordinates, so that no
text overlaps a line. The AWS Architecture Icons come from the `diagrams`
package, which must be installed; it is used only as the icon source.

    python aws.py

Writes aws-architecture.svg next to this file, and aws-architecture.png as well
when `rsvg-convert` is available.
"""

import base64
import shutil
import subprocess
from dataclasses import dataclass
from html import escape
from pathlib import Path

import diagrams

ICONS = Path(diagrams.__file__).resolve().parent.parent / "resources" / "aws"
HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 1780, 1060
ICON = 80
FONT = "Helvetica, Arial, sans-serif"
INK = "#232F3E"
MUTED = "#687078"


@dataclass(frozen=True)
class Group:
    label: str
    x: int
    y: int
    w: int
    h: int
    stroke: str
    fill: str = "none"
    dashed: bool = False
    label_right: bool = False


@dataclass(frozen=True)
class Node:
    icon: str
    cx: int
    cy: int
    lines: tuple[str, ...]

    @property
    def left(self) -> int:
        return self.cx - ICON // 2

    @property
    def right(self) -> int:
        return self.cx + ICON // 2

    @property
    def top(self) -> int:
        return self.cy - ICON // 2

    @property
    def bottom(self) -> int:
        """The bottom of the node's caption, not of its icon."""
        return self.cy + ICON // 2 + 8 + 16 * len(self.lines)


GROUPS = [
    Group("AWS Cloud", 200, 30, 1410, 1000, INK),
    Group("Region: ap-southeast-2 (Sydney)", 440, 70, 1150, 940, "#00A4A6", dashed=True),
    Group("Default VPC", 470, 110, 760, 880, "#8C4FFF"),
    # The load balancer and the database share the same private subnets; they are
    # drawn as two boxes so that requests read from top to bottom.
    Group("Private subnets", 500, 150, 260, 190, "#00A4A6", fill="#E6F6F7"),
    Group("Public subnets", 500, 400, 700, 320, "#7AA116", fill="#F2F6E8"),
    Group(
        "Amazon ECS on Fargate (ARM64)", 520, 440, 660, 260, "#ED7100",
        fill="#FDF1E7", dashed=True, label_right=True,
    ),
    Group("Private subnets", 500, 780, 700, 190, "#00A4A6", fill="#E6F6F7"),
]

USERS = Node("general/users.png", 100, 230, ("Users",))
CDN = Node("network/cloudfront.png", 300, 230, ("Amazon CloudFront", "+ CloudFront Functions", "(SPA rewrite)"))
S3 = Node("storage/simple-storage-service-s3.png", 300, 510, ("Amazon S3", "frontend build"))
ALB = Node("network/elb-application-load-balancer.png", 640, 230, ("Application Load Balancer", "(internal)"))
API = Node("compute/elastic-container-service-service.png", 640, 530, ("api service", "FastAPI"))
MIGRATE = Node("compute/elastic-container-service-task.png", 850, 530, ("migrate task", "(one-off)"))
INGEST = Node("compute/elastic-container-service-task.png", 1060, 530, ("ingest task", "(scheduled)"))
RDS = Node("database/rds-postgresql-instance.png", 850, 860, ("Amazon RDS", "PostgreSQL 16 + pgvector"))
ECR = Node("compute/ec2-container-registry.png", 1410, 180, ("Amazon ECR", "api image (ARM64)"))
SECRETS = Node("security/secrets-manager.png", 1410, 340, ("AWS Secrets Manager", "RDS master password"))
SCHEDULER = Node("integration/eventbridge-scheduler.png", 1410, 660, ("Amazon EventBridge", "Scheduler"))
LOGS = Node("management/cloudwatch-logs.png", 1410, 860, ("Amazon CloudWatch", "Logs"))
NASA = Node("general/internet-alt1.png", 1700, 515, ("NASA APOD API",))

NODES = [USERS, CDN, S3, ALB, API, MIGRATE, INGEST, RDS, ECR, SECRETS, SCHEDULER, LOGS, NASA]

# (points, dashed, label, label x, label y, label anchor)
EDGES = [
    ([(USERS.right + 4, 230), (CDN.left - 4, 230)], False, "HTTPS", 168, 220, "middle"),
    ([(CDN.cx, CDN.bottom + 6), (S3.cx, S3.top - 6)], False, "/*  (OAC)", 312, 432, "start"),
    ([(CDN.right + 4, 230), (ALB.left - 4, 230)], False, "/v1/*", 352, 222, "start"),
    ([(ALB.cx, ALB.bottom + 6), (API.cx, API.top - 6)], False, ":8000", 652, 375, "start"),
    ([(API.cx, API.bottom + 6), (API.cx, 750), (820, 750), (820, RDS.top - 6)], False, "", 0, 0, ""),
    ([(MIGRATE.cx, MIGRATE.bottom + 6), (MIGRATE.cx, RDS.top - 6)], False, "", 0, 0, ""),
    ([(INGEST.cx, INGEST.bottom + 6), (INGEST.cx, 750), (880, 750), (880, RDS.top - 6)], False,
     "5432 · TLS verify-full", 894, 806, "start"),
    ([(INGEST.right + 4, 515), (NASA.left - 4, 515)], False, "HTTPS", 1265, 507, "middle"),
    ([(SCHEDULER.left - 4, 660), (1130, 660), (1130, 550), (INGEST.right + 4, 550)], False,
     "daily", 1300, 652, "middle"),
    ([(ECR.left - 4, 180), (1120, 180), (1120, 436)], True, "image pull", 1300, 172, "middle"),
    ([(SECRETS.left - 4, 340), (1150, 340), (1150, 436)], True, "DB credentials", 1300, 332, "middle"),
    ([(1182, 680), (1290, 680), (1290, 860), (LOGS.left - 4, 860)], True, "logs", 1300, 780, "start"),
]


def text(x: float, y: float, content: str, *, size: int = 13, fill: str = INK,
         anchor: str = "start", weight: str = "normal") -> str:
    return (
        f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{escape(content)}</text>'
    )


def render_group(g: Group) -> str:
    dash = ' stroke-dasharray="8 5"' if g.dashed else ""
    rect = (
        f'<rect x="{g.x}" y="{g.y}" width="{g.w}" height="{g.h}" rx="6" fill="{g.fill}" '
        f'stroke="{g.stroke}" stroke-width="2"{dash}/>'
    )
    if g.label_right:
        label = text(g.x + g.w - 12, g.y + 22, g.label, fill=g.stroke, anchor="end")
    else:
        label = text(g.x + 12, g.y + 22, g.label, fill=g.stroke)
    return rect + label


def render_node(n: Node) -> str:
    data = base64.b64encode((ICONS / n.icon).read_bytes()).decode()
    parts = [
        f'<image x="{n.left}" y="{n.top}" width="{ICON}" height="{ICON}" '
        f'href="data:image/png;base64,{data}"/>'
    ]
    for i, line in enumerate(n.lines):
        parts.append(text(n.cx, n.cy + ICON // 2 + 20 + 16 * i, line, anchor="middle"))
    return "".join(parts)


def render_edge(points, dashed, label, lx, ly, anchor) -> str:
    color = MUTED if dashed else INK
    marker = "url(#muted-arrow)" if dashed else "url(#arrow)"
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    path = " ".join(f"{x},{y}" for x, y in points)
    out = (
        f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.6"'
        f'{dash} marker-end="{marker}"/>'
    )
    if label:
        out += text(lx, ly, label, size=12, fill=color, anchor=anchor)
    return out


def render_legend() -> str:
    x, y = 20, 900
    return "".join([
        text(x, y, "Legend", size=12, weight="bold"),
        f'<line x1="{x}" y1="{y + 20}" x2="{x + 40}" y2="{y + 20}" stroke="{INK}" '
        'stroke-width="1.6" marker-end="url(#arrow)"/>',
        text(x + 48, y + 24, "request / data", size=12),
        f'<line x1="{x}" y1="{y + 44}" x2="{x + 40}" y2="{y + 44}" stroke="{MUTED}" '
        'stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#muted-arrow)"/>',
        text(x + 48, y + 48, "supporting", size=12, fill=MUTED),
    ])


def arrow_marker(marker_id: str, color: str) -> str:
    return (
        f'<marker id="{marker_id}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" '
        f'markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
    )


def build_svg() -> str:
    body = [
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="white"/>',
        *(render_group(g) for g in GROUPS),
        *(render_edge(*e) for e in EDGES),
        *(render_node(n) for n in NODES),
        # The /v1/* edge crosses three borders, so its second line sits clear of them.
        text(352, 250, "VPC origin", size=12),
        render_legend(),
    ]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}"><defs>{arrow_marker("arrow", INK)}'
        f'{arrow_marker("muted-arrow", MUTED)}</defs>{"".join(body)}</svg>'
    )


def main() -> None:
    svg_path = HERE / "aws-architecture.svg"
    svg_path.write_text(build_svg(), encoding="utf-8")
    if shutil.which("rsvg-convert"):
        subprocess.run(
            ["rsvg-convert", "--zoom", "1.5", "-o", str(HERE / "aws-architecture.png"), str(svg_path)],
            check=True,
        )


if __name__ == "__main__":
    main()
