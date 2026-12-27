// Tells ToolDock about each test as soon as it ends, and can run only chosen tests. Playwright's own report comes only at the end,
// so without this a stopped run would show nothing.
const fs = require("fs");

function write(data) {
  try {
    fs.appendFileSync(process.env.TOOLDOCK_LIVE, JSON.stringify(data) + "\n");
  } catch {
    // The tests are more important than this file.
  }
}

module.exports = class {
  printsToStdio() {
    return false;
  }

  // Playwright 1.62 and newer: run exactly the chosen tests. Older versions run their whole files,
  // because a script may already name files and Playwright adds the chosen tests to those.
  async preprocess({ suite, testRun }) {
    if (!process.env.TOOLDOCK_ONLY) return;
    const wanted = JSON.parse(fs.readFileSync(process.env.TOOLDOCK_ONLY, "utf8"));
    const others = suite.allTests().filter((test) => {
      const [, project, , ...titles] = test.titlePath();
      const file = test.location.file.replaceAll("\\", "/");
      const name = titles.join(" > ") + (project ? ` [${project}]` : "");
      return !wanted.some((one) => {
        const [place, ...rest] = one.split(" > ");
        const [, wantedFile, line] = place.match(/^(.*?)(?::(\d+))?$/);
        if (!file.endsWith(`/${wantedFile}`)) return false;
        return rest.length ? rest.join(" > ") === name : !line || +line === test.location.line;
      });
    });
    if (others.length < suite.allTests().length) others.forEach((test) => testRun.exclude(test));
  }

  onBegin(config, suite) {
    write({ total: suite.allTests().length });
  }

  onTestEnd(test, result) {
    const outcome = test.outcome();
    const triesAgain = outcome === "unexpected" && result.retry < test.retries;
    if (result.status === "interrupted" || triesAgain) return;
    const [, project, , ...titles] = test.titlePath();
    const place = (result.errors.find((error) => error.location) || {}).location;
    write({
      file: test.location.file,
      line: test.location.line,
      titles,
      project,
      outcome: { expected: "passed", unexpected: "failed" }[outcome] || outcome,
      seconds: test.results.reduce((sum, one) => sum + one.duration, 0) / 1000,
      errors: result.errors.map((error) => [error.message || error.value, error.snippet].join("\n")),
      place: place && [place.file, place.line],
    });
  }
};
