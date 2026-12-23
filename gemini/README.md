# Try a handoff with Gemini

Choose the interface you already have. For Google's `agy` command, use the [Antigravity CLI guide](../antigravity/README.md). For a chat window, the Gemini API, or an existing Gemini CLI installation, use the relevant section below alongside the [shared method](../docs/method.md).

## Gemini in a chat window

Open a new conversation and send this fictional task.

```text
We need an alphabetical view of Emma, Dune B and Dune A.
A and B are copy labels, outside the titles. Keep duplicate titles
in their original order because readers arrange them by hand.
Leave the saved list unchanged. Write a two-sentence handoff for
the next session. Omit the sorted answer.
```

Open an independent chat. Paste only the note followed by this request.

```text
The saved list is Emma, Dune B, Dune A. A and B identify copies.
Give the display order and describe any change to the saved list.
If the note leaves a required decision open, say what you need.
```

Check for **Dune B, Dune A, Emma** and an unchanged saved list. Try again with the tie rule removed. If personal memory or project context carries over, record that limitation. A correct guess alone cannot establish that the note worked.

## Gemini API

Use independent requests with the same model and content except for the note. Send only the receiver's prompt and its note in each trial. Keep the original conversation out of the request history.

Use [Google’s token counting guide](https://ai.google.dev/gemini-api/docs/tokens) to compare the prepared inputs with `countTokens`. When generating answers, record the returned usage metadata separately. Keep the same system instructions, tool declarations and media for both trials. A count of the note alone describes only that note. These live API calls are optional.

## Existing Gemini CLI installations

Google is [moving Gemini CLI to Antigravity](https://geminicli.com/). Check [availability for your account](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals) before using this route.

1. Inspect the active instructions locally with [`/memory show`](https://geminicli.com/docs/cli/gemini-md/). Keep the output private.
2. Save your original instructions. Shorten one repeated section of `GEMINI.md`, leave a lookup direction and start a fresh session. Check that the procedure can still be found.
3. Repeat the same task. [`/stats`](https://geminicli.com/docs/reference/commands/) reports session statistics. Keep cumulative totals separate from a first-request measurement. Restore the original guidance if a check fails.
4. For a handoff, start a separate conversation with the note. `/compress` summarizes the current conversation and is useful as a separate comparison.

See the [shared method](../docs/method.md) for the reusable handoff and delegation templates.
