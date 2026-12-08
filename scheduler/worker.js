// Cloudflare Worker: fires the daily-sync GitHub Actions workflow on a cron.
// GitHub's own `schedule` trigger never fired for this repo, so this is the clock.

export default {
  async scheduled(_controller, env) {
    const url = `https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${env.WORKFLOW_FILE}/dispatches`;
    const response = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "daily-sync-scheduler",
      },
      body: JSON.stringify({ ref: env.GIT_REF }),
    });

    // Throwing marks the cron invocation as failed in the Cloudflare dashboard.
    if (!response.ok) {
      throw new Error(`GitHub dispatch failed: ${response.status} ${await response.text()}`);
    }
    console.log(`Dispatched ${env.WORKFLOW_FILE} on ${env.GITHUB_REPO}@${env.GIT_REF}`);
  },
};
