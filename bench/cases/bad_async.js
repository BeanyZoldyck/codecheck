// Fetch all URLs concurrently and return their bodies in input order.
async function fetchAll(urls) {
  const out = [];
  urls.forEach(async (u) => {
    const r = await fetch(u);
    out.push(await r.text());
  });
  return out;
}
module.exports = { fetchAll };
