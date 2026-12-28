# What ToolDock can and cannot read

When something is missing, ToolDock tells your AI. Your AI should then tell you.

| File | It reads | It does not read |
|---|---|---|
| **PDF** | Text and tables, with page numbers | Scanned pages, text inside pictures. It names these pages |
| **Word** `.docx` | Text, tables, comments, page headers and footers | Text inside pictures, charts |
| **Excel** `.xlsx` | Values as Excel shows them, comments, hidden rows and columns | Charts, pictures |
| **PowerPoint** `.pptx` | Text, tables, notes, comments, diagrams, hidden slides, the numbers of charts | Text inside pictures |
| **CSV, text, Markdown** | Everything | |

It cannot open old Office files (`.doc`, `.xls`, `.ppt`) or files with a password. Save them as a new file without a password first.

## Bangla, Hindi and similar languages

Many PDFs in these languages store some letters wrongly. You see them correctly on the screen, but a program gets misspelled words. ToolDock repairs what it can and warns your AI, but a search can still miss words. Word, Excel and PowerPoint files do not have this problem.

## Sizes

- PDF: up to 2,000 pages
- Excel and CSV: the first 5,000 rows and 200 columns of each table. Your AI should not add up a longer table

## Excel

- ToolDock shows percent, money and dates like Excel does, but never hides cents that Excel rounds away.
- If a program saved a formula without its result, ToolDock says so. Open the file in Excel and save it once.

## Savings

Savings are estimates. They compare ToolDock with an AI that reads the whole document or output. An AI that already reads only parts saves less. In 24 real commands, outputs under 1,000 tokens got only 4% smaller, and longer ones 80%. The money uses the public API price of the model that you choose in Settings.
