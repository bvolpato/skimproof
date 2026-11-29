# Sources from other tools

`capture` opens public pages and local files by itself. For a page that needs a sign-in, or text from a fetch tool or an MCP server, save the documents in a folder first. Then run `"$SK" capture <folder> -o "$B"`.

## Confluence

```bash
scripts/confluence-pages -o pages "https://site.atlassian.net/wiki/spaces/X/pages/123" "https://site.atlassian.net/wiki/spaces/X/pages/456/**"
"$SK" capture pages -o "$B"
```

`/**` adds all pages below a page, also below folders. Each target becomes one group. The script saves the rendered page, so images, excerpts from other pages, and status labels stay. It prints each image that it could not get. It needs `CONFLUENCE_EMAIL` and `CONFLUENCE_TOKEN`.

## Other fetch tools and MCP servers

Write one file for each document, in one folder for each group:

```
pages/01-overview/01-plan.md
pages/02-data/01-formats.md
```

Start a Markdown file with front matter. The page uses it for names, links, groups, and dates.

```
---
title: Data formats
url: https://example.com/formats
group: Data
updated: 2026-11-20
---
```

- Save what the tool returned. Do not shorten, reorder, or correct it: quotes must match the original.
- Save images next to the text, and link them with a relative path.
- If a tool prints several documents in one stream, pipe it: `tool ... | "$SK" capture - -o "$B"`. A line `<!-- next-doc -->` or `<!-- name:next-doc -->` separates documents.

## Check that nothing is missing

Text that a tool dropped leaves no trace in the bundle, so compare with the original before you read:

- Count the images on the original pages and in the bundle. Many Markdown exports drop all images without a message. If images are missing, get the rendered HTML or download the files. If you cannot, tell the user which pages have figures that the brief does not cover.
- List the child pages with the source tool and compare with the documents that `capture` printed. Folders can hide pages.
- Look for content that the tool leaves out: excerpts from other pages, comments, diagrams from plug-ins, and collapsed sections.
- `capture` lists empty documents and skipped images. Open one if it can matter.

## Private sources

The brief holds quotes of the sources. Keep the bundle where the sources may be, and do not publish it or send it to a service that may not have them.
