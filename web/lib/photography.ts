const dimensions: Record<string, [number, number]> = {
  "/products/material-origin.webp": [2121, 1414],
  "/products/fiber-closeup.webp": [1145, 860],
  "/products/tee.webp": [848, 1264],
  "/products/jeans.webp": [2048, 1365],
  "/products/jacket.webp": [1024, 1365],
};
export function photoSources(src: string, sizes: string) {
  const size = dimensions[src];
  if (!size) return {};
  const [width, height] = size;
  const variants = width > 1400 ? [480, 960] : [480];
  return {
    width,
    height,
    sizes,
    srcSet: [
      ...variants.map(
        (w) => src.replace(".webp", "-" + w + ".webp") + " " + w + "w",
      ),
      src + " " + width + "w",
    ].join(", "),
  };
}
