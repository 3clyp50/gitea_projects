# Gitea Projects

Your project's Git work, right beside the chat. See what changed, read every diff, follow the branch's commits and keep an eye on pull requests, statuses and reviews on your own Gitea, all without leaving Agent Zero v3.

![Working changes and a diff in a floating Gitea window](screenshots/diff.webp)

## What you get

The **Gitea** button below the composer opens a panel in the canvas. It follows the current chat's project, and the menu beside the repository name switches to any other project with a remote on your Gitea.

**Changes** lists every file you or the agent touched, with line counts. Pick one to read its diff with line numbers and the changed words marked. The other files stay collapsed around it, ready to open in place, and the arrows step through them in order. **Ask for a review** and **Draft a commit message** put a ready request in the chat box.

**Commits** shows the branch's history since a base you choose, the files it changed overall, and each commit's own files. Opening a file shows the rest of that commit collapsed around it.

<img src="screenshots/commits.webp" width="647" alt="Commits since main, with the files changed on the branch">

**Pull requests** lists open pull requests for the selected remote, each with its commit statuses and review state. This branch's request comes first and stays pinned above the tabs, followed by the ones waiting on your review. Once the branch is on Gitea, the panel offers to open one.

<img src="screenshots/pull-requests.webp" width="647" alt="Pull requests with statuses and review state">

**Worktrees** lists every worktree of the repository with its uncommitted changes. Open the project that uses one, or copy its path. The branch chip beside the model preset brings the same list to the composer, and jumps to a chat already attached to another worktree.

<img src="screenshots/worktrees.webp" width="647" alt="Worktrees with their branches and changes">

A project without Git can clone its repository from the panel or from **Edit project → Git Repository**. Docked in a narrow canvas, a diff replaces the file list. In a wider canvas or a floating window, they sit side by side.

## Connecting your Gitea

Enter your **Gitea URL** in plugin settings (**Settings → External → Gitea Projects**), including any reverse-proxy prefix. That is all the local views need, and they work offline.

Pull requests and publishing also need an account. The server operator trusts each HTTPS instance by giving it a credential prefix in the server environment:

```text
A0_GITEA_PROJECTS_INSTANCES={"https://git.example.org/forge":"GITEA_TEAM"}
```

Then pick one or both ways in, saved in A0 Secrets or the server environment. Plugin settings show what this server has without revealing any values, link to your instance's applications page and copy each name.

- **Share a token.** Set `GITEA_TEAM_TOKEN` to a personal access token with `read:user` and `read:repository`. Everyone using this Agent Zero shares it.
- **Sign in.** Register an OAuth2 application on Gitea 1.23 or later and set `GITEA_TEAM_CLIENT_ID`. Each person then chooses **Sign in** in the panel and uses their own account. Public clients use S256 PKCE, and a confidential client also needs `GITEA_TEAM_CLIENT_SECRET`.

Sign-in sends people back to Agent Zero, so it needs the public address and the matching callback on the OAuth2 application:

```text
A0_PROJECTS_PUBLIC_URL=http://127.0.0.1:32081
callback: http://127.0.0.1:32081/usr/plugins/gitea_projects/webui/callback.html
```

Use your real HTTPS address on a hosted instance, and restart after changing the environment. A sign-in belongs to the browser session that made it. **Disconnect** ends it, and so do a server restart and the optional **Sign people out after** limit in settings. For a private certificate authority, point `REQUESTS_CA_BUNDLE` at its PEM bundle. [Gitea OAuth2 and scopes](https://docs.gitea.com/development/oauth2-provider/)

## Publishing a branch

Set `GITEA_TEAM_ALLOW_PUSH=true` in the server environment and the bottom of the panel can push the current branch. Sign-in then asks for `write:repository`, and a token needs that scope too. **Preview push** shows the account, remote, branch and commit. **Push this commit** then sends only that committed tip to the branch of the same name. A different commit, branch, account or destination needs a fresh preview.

The remote needs a single HTTPS push URL on the configured instance. Gitea can still refuse the push for diverged history or branch protection.

## Good to know

- Tokens stay on the server, and the browser never sees them.
- Diffs come from your local Git, without external diff tools or text conversion filters. Very large diffs stop at 512 KB.
- Hosted features call your Gitea directly and follow its access rules and API limits.
- Tests use disposable repositories, synthetic accounts and a local HTTPS Git server. Run `python -m pytest usr/plugins/gitea_projects/tests` from the Agent Zero root, with Git and OpenSSL installed.

Brand artwork comes from [The Gitea Authors](https://github.com/go-gitea/gitea/blob/main/assets/logo.svg). The upstream project license is in ARTWORK-LICENSE.
