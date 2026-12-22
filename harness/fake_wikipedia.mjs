/**
 * A pretend Wikipedia inside a Node program, loaded with NODE_OPTIONS=--import=<this file>.
 *
 * Every https request the program makes is answered here instead, so nothing leaves the machine and
 * the articles never change. Searching for "offline" fails.
 */
import http from "node:http";
import https from "node:https";
import { syncBuiltinESMExports } from "node:module";

const long = Array.from({ length: 12 }, (_, i) =>
  `Paragraph ${i + 1} of a long article about rivers, which goes on for longer than the screen is tall and wraps onto a second line.`);
const pages = [
  [1, "Otter", "Subfamily of mammals", "'''Otters''' are carnivorous mammals in the subfamily Lutrinae.\n\nThey can live up to 16 years."],
  [2, "Otterbein University", "Private university in Westerville, Ohio, US", "'''Otterbein University''' is a private university."],
  [3, "Otters in Singapore", undefined, "There are '''otters in Singapore'''."],
  [4, "River", "Natural flowing watercourse", long.join("\n\n")],
  [5, "Åre", "Locality in Jämtland, Sweden", "'''Åre''' is a locality in Sweden 🎿."],
];

const server = http.createServer((request, response) => {
  const { searchParams } = new URL(request.url, "https://en.wikipedia.org");
  const search = searchParams.get("gpssearch");
  let found;
  if (search === null) {
    const id = Number(searchParams.get("pageids") ?? searchParams.get("curid"));
    found = pages.filter(page => page[0] === id).map(([pageid, title, , text]) =>
      ({ pageid, ns: 0, title, revisions: [{ slots: { main: { "*": text } }, "*": text }] }));
  } else if (search === "offline") {
    request.socket.destroy();
    return;
  } else {
    found = pages.filter(([, title]) => title.toLowerCase().startsWith(search.toLowerCase()))
      .map(([pageid, title, description], i) => ({ pageid, ns: 0, title, index: i + 1, description }));
  }
  response.setHeader("content-type", "application/json");
  const body = { batchcomplete: "" };
  if (found.length > 0) body.query = { pages: Object.fromEntries(found.map(page => [page.pageid, page])) };
  response.end(JSON.stringify(body));
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
server.unref();
const { port } = server.address();

https.request = (url, options, callback) => {
  // Called with (url, options, callback), or without the url.
  if (typeof url !== "string" && !(url instanceof URL)) [url, options, callback] = [undefined, url, options];
  const path = url ? new URL(url).pathname + new URL(url).search : options.path;
  const { method, headers } = options ?? {};
  return http.request({ host: "127.0.0.1", port, path, method, headers }, callback);
};
https.get = (...args) => https.request(...args).end();
syncBuiltinESMExports();
