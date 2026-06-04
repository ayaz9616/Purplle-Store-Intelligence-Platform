Root cause of Next.js build error "File '/app/app/page.tsx' is not a module":
- dashboard/app/page.tsx (route module) is truncated / unterminated JSX in the provided content (ends at: <span>).
- This makes TypeScript fail to parse the file as a valid module.

Fix:
- Restore the full, syntactically complete dashboard/app/page.tsx (balance tags, complete JSX, close the Home component and file).

Note:
- I cannot output a fully corrected page.tsx because the remaining file contents were not provided (the file content was cut off mid-JSX).

