import { ImageResponse } from "next/og";

export const alt = "OriginWeave — The Digital Product Passport Infrastructure";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

const matrix = ["......", "...###", "...###", "...+##", ".++++#", "..++++"];

export default function SocialImage() {
  return new ImageResponse(
    <div style={{
      display: "flex", flexDirection: "column", justifyContent: "center",
      width: "100%", height: "100%", padding: 70, background: "#e2fe78", color: "#101010",
    }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: 162, height: 470, background: "#dddddf" }} />
      <div style={{ position: "absolute", left: 162, top: 244, width: 76, height: 226, background: "#dddddf" }} />
      <div style={{ position: "absolute", left: 238, top: 357, width: 76, height: 113, background: "#dddddf" }} />
      <div style={{ position: "absolute", right: 0, bottom: 34, display: "flex", flexDirection: "column" }}>
        {matrix.map((row, y) => (
          <div key={y} style={{ display: "flex" }}>
            {Array.from(row, (tile, x) => (
              <div key={x} style={{
                width: 80, height: 80, border: "1px solid #10101026",
                background: tile === "#" ? "#dddddf" : tile === "+" ? "#ddebb0" : "#e2fe78",
              }} />
            ))}
          </div>
        ))}
      </div>
      <div style={{ position: "absolute", top: 46, left: 70, display: "flex", fontSize: 28, fontWeight: 700 }}>OriginWeave</div>
      <div style={{ display: "flex", flexDirection: "column", fontSize: 82, fontWeight: 500, letterSpacing: -6, lineHeight: 1.02 }}>
        <span>The Digital</span>
        <span>Product Passport</span>
        <span>Infrastructure</span>
      </div>
    </div>,
    size,
  );
}
