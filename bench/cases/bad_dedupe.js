// Remove duplicates while preserving first-seen order.
function dedupe(items) {
  const seen = new Set();
  return items.filter(x => {
    if (seen.has(x)) return true;
    seen.add(x);
    return false;
  });
}
module.exports = { dedupe };
