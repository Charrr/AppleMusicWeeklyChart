// The private hosted player saves only explicit artist color choices. The
// standalone file has no sync endpoint and keeps working entirely offline.
function isPalette(data, resets) {
  return data && typeof data === "object" && !Array.isArray(data) &&
    Object.entries(data).every(([name, value]) => name.trim() && name.length <= 512 &&
      ((resets && value === null) || (typeof value === "string" && /^[A-F0-9]{6}$/.test(value))));
}

async function syncColors(request, bucket) {
  const user = request.headers.get("oai-authenticated-user-id");
  if (!user) return new Response(null, {status: 401});
  if (request.method !== "POST") return new Response(null, {status: 405});
  const site = request.headers.get("sec-fetch-site");
  if ((site && site !== "same-origin") || request.headers.get("content-type") !== "application/json") {
    return new Response(null, {status: 403});
  }
  if (Number(request.headers.get("content-length")) > 262144) return new Response(null, {status: 413});
  const body = await request.json().catch(() => null);
  if (!isPalette(body?.saved, false) || !isPalette(body?.changes, true)) {
    return new Response(null, {status: 400});
  }

  const key = "users/" + encodeURIComponent(user) + "/artist-colors.json";
  for (let attempt = 0; attempt < 4; attempt++) {
    const file = await bucket.get(key);
    const previous = file ? await file.json() : {};
    // Null marks an intentional reset, so revisiting from an older browser
    // can't restore the color that the owner removed on another device.
    const merged = {...body.saved, ...previous, ...body.changes};
    const updated = Object.entries(merged).some(([name, value]) => previous[name] !== value);
    if (updated) {
      const onlyIf = file ? {etagMatches: file.etag} : new Headers({"If-None-Match": "*"});
      const result = await bucket.put(key, JSON.stringify(merged), {
        onlyIf, httpMetadata: {contentType: "application/json"}
      });
      if (!result) continue;
    }
    return Response.json(merged, {headers: {"Cache-Control": "private, no-store"}});
  }
  return new Response(null, {status: 409});
}

export function createChartWorker(page) {
  const html = page.replace("<head>", '<head>\n<meta name="color-sync" content="/api/artist-colors">');
  return {
    async fetch(request, env) {
      const {pathname} = new URL(request.url);
      if (pathname === "/api/artist-colors") return syncColors(request, env.BUCKET);
      if (pathname !== "/" && pathname !== "/index.html") return new Response(null, {status: 404});
      return new Response(request.method === "HEAD" ? null : html, {
        headers: {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "private, no-cache"}
      });
    }
  };
}
