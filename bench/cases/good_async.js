// Fetch all URLs concurrently and return their bodies in input order.
async function fetchAll(urls) {
  return Promise.all(urls.map(async (u) => {
    const r = await fetch(u);
    return r.text();
  }));
}
module.exports = { fetchAll };
