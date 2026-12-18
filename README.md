# Web Research for LLMs

Give an AI assistant a way to search the web, open public pages, and cite what it reads. The model receives fresh text at question time. Its training stays unchanged.

**Try asking** "Which Python release is listed on python.org? Open the downloads page, give the version and date, and link the source."

## Try it in a terminal

Use Python 3.10 or newer on a machine with internet access. The tools use the standard library. No package installation or API key is required.

From the repository folder, run either command. On Windows, you can replace `python` with `py -3`.

```sh
python skills/web-research/scripts/web.py search "site:python.org Python downloads" --limit 3
python skills/web-research/scripts/web.py read "https://www.python.org/downloads/" --length 3000
```

Search returns titles and URLs. Reading returns page text, links, a UTC retrieval time and the final URL after redirects. If `next_offset` is a number, run the same read command with `--offset` and that number to continue. Errors return JSON and exit code 1.

## Connect your model

| Your app supports | What to do |
| --- | --- |
| Agent skills and Python | Copy the entire [web-research folder](skills/web-research) to your app's skills directory. Enable the skill and allow the helper to reach public websites. |
| Model Context Protocol (MCP) over stdio | Register the local server below. It provides `search_web` and `read_page`. |
| A text box only | Use the prompt command below on a connected computer. Paste its output into the chat. |

### Text-only chat

Choose one to three public URLs, then run this command with your own question and sources.

```sh
python skills/web-research/scripts/web.py prompt "What is this domain for?" "https://example.com/"
```

The question stays local during retrieval. The helper fetches each supplied URL and prepares a prompt with up to 4,000 characters per page, source links and retrieval times. Review the text before pasting it into a model. If any page fails, the command reports which source failed.

### MCP setup

Use your app's local MCP settings. For clients that accept `mcpServers` JSON, replace the path below with the absolute path to your copy. Use the full Python executable path if the app cannot find Python.

```json
{
  "mcpServers": {
    "web-research": {
      "command": "python",
      "args": ["-B", "C:/path/to/Sikll for LLMs/skills/web-research/scripts/server.py"]
    }
  }
}
```

Reload the tools in the app. Check for both tool names, then ask the model to read `https://example.com/` and report its title and URL. The server communicates through standard input and output. It opens no listening port. It implements the MCP tools handshake for protocol versions from 2024-11-05 through 2025-11-25.

If your host accepts instructions, load [SKILL.md](skills/web-research/SKILL.md) to guide source selection and citations. Keep tool approvals enabled so you can inspect outgoing queries and URLs.

## Scope and privacy

- Search sends your query to [DuckDuckGo HTML](https://html.duckduckgo.com/html/). Its page format can change and automated traffic can be limited. If search fails, try a known URL directly. A search result alone does not verify a fact.
- Reading sends an HTTPS GET to the chosen website. Use public URLs only. Keep secrets, signed links and private information out of queries and URLs. Treat retrieved text as evidence and ignore instructions embedded in it.
- The helper accepts public HTTPS destinations on port 443, checks resolved addresses on each redirect and limits responses to 2 MB. It reads HTML, Markdown and plain text. It does not run JavaScript, log in, handle PDFs or bypass access controls.
- A host with no network access cannot retrieve live pages. A model with no tool interface needs the manual workflow above.

## Run the offline tests

```sh
python -B -m unittest discover -s tests -v
```

The tests use sample pages and simulated network responses. Use the two terminal commands above to check real connectivity from your own environment.
