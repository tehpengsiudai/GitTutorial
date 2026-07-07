// Renders a note/prayer as a static PNG bitmap. Everything drawn here comes
// from text already loaded into the page — no app URL, document ID, or
// listener is ever embedded in the image, so sharing it can't expose a live
// link into Firestore.

const PALETTE = {
  prayer: { bgFrom: "#F3E6D3", bgTo: "#E4EDDC", accent: "#6E8B5A", label: "🙏 ANSWERED PRAYER" },
  sermon: { bgFrom: "#FBF3E7", bgTo: "#F1DDD2", accent: "#C1694F", label: "📖 SERMON NOTE" },
};

function roundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function wrapLine(ctx, text, maxWidth) {
  const words = text.split(/\s+/).filter(Boolean);
  const lines = [];
  let current = "";
  for (const word of words) {
    const test = current ? `${current} ${word}` : word;
    if (current && ctx.measureText(test).width > maxWidth) {
      lines.push(current);
      current = word;
    } else {
      current = test;
    }
  }
  if (current) lines.push(current);
  return lines.length ? lines : [""];
}

function wrapParagraphs(ctx, text, maxWidth) {
  return (text || "").split("\n").flatMap((para) => (para.trim() === "" ? [""] : wrapLine(ctx, para, maxWidth)));
}

export function renderCard(canvas, data) {
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  const palette = PALETTE[data.kind] || PALETTE.sermon;

  ctx.clearRect(0, 0, W, H);

  const bgGrad = ctx.createLinearGradient(0, 0, W, H);
  bgGrad.addColorStop(0, palette.bgFrom);
  bgGrad.addColorStop(1, palette.bgTo);
  ctx.fillStyle = bgGrad;
  ctx.fillRect(0, 0, W, H);

  const pad = 72;
  ctx.save();
  ctx.shadowColor = "rgba(58,46,40,0.18)";
  ctx.shadowBlur = 40;
  ctx.shadowOffsetY = 12;
  ctx.fillStyle = "#FFFFFF";
  roundRectPath(ctx, pad, pad, W - pad * 2, H - pad * 2, 40);
  ctx.fill();
  ctx.restore();

  const contentX = pad + 56;
  const contentWidth = W - pad * 2 - 112;
  let cursorY = pad + 100;

  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";

  ctx.fillStyle = palette.accent;
  ctx.font = "600 28px Georgia, 'Times New Roman', serif";
  ctx.fillText(palette.label, contentX, cursorY);
  cursorY += 64;

  ctx.fillStyle = "#3A2E28";
  ctx.font = "700 52px Georgia, 'Times New Roman', serif";
  for (const line of wrapLine(ctx, data.title || "", contentWidth)) {
    ctx.fillText(line, contentX, cursorY);
    cursorY += 62;
  }
  cursorY += 8;

  if (data.subtitle) {
    ctx.fillStyle = palette.accent;
    ctx.font = "600 32px Georgia, 'Times New Roman', serif";
    ctx.fillText(data.subtitle, contentX, cursorY);
    cursorY += 54;
  }

  cursorY += 16;
  ctx.fillStyle = "#3A2E28";
  ctx.font = "400 34px -apple-system, sans-serif";
  const lineHeight = 46;
  const footerZone = 130;
  const maxLines = Math.max(1, Math.floor((H - pad - footerZone - cursorY) / lineHeight));
  const bodyLines = wrapParagraphs(ctx, data.body, contentWidth);
  const shown = bodyLines.slice(0, maxLines);
  const truncated = bodyLines.length > maxLines;

  shown.forEach((line, i) => {
    const isLast = i === shown.length - 1;
    ctx.fillText(isLast && truncated ? `${line.trimEnd()}…` : line, contentX, cursorY);
    cursorY += lineHeight;
  });

  ctx.fillStyle = "#7A6A5D";
  ctx.font = "500 26px -apple-system, sans-serif";
  ctx.fillText(data.footer || "", contentX, H - pad - 56);

  ctx.textAlign = "right";
  ctx.fillStyle = palette.accent;
  ctx.font = "600 26px Georgia, 'Times New Roman', serif";
  ctx.fillText("Forever Praise Cell Group", W - pad - 56, H - pad - 56);
  ctx.textAlign = "left";
}

export function openExportModal(data) {
  const modal = document.getElementById("export-modal");
  const canvas = document.getElementById("export-canvas");
  const downloadBtn = document.getElementById("export-download-btn");
  const shareBtn = document.getElementById("export-share-btn");

  renderCard(canvas, data);
  modal.hidden = false;

  const filename = `${data.kind}-${(data.title || "card")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, 40)}.png`;

  downloadBtn.onclick = () => {
    canvas.toBlob((blob) => {
      if (!blob) return;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }, "image/png");
  };

  if (navigator.share && navigator.canShare) {
    shareBtn.hidden = false;
    shareBtn.onclick = () => {
      canvas.toBlob(async (blob) => {
        if (!blob) return;
        const file = new File([blob], filename, { type: "image/png" });
        if (navigator.canShare({ files: [file] })) {
          try {
            await navigator.share({ files: [file], title: data.title || "" });
          } catch {
            // user dismissed the share sheet
          }
        }
      }, "image/png");
    };
  } else {
    shareBtn.hidden = true;
  }
}
