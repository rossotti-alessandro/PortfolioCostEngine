/** One readable name per document, the same on every screen: "Bank Alpha: Price schedule" (SC-8.39).
 *  The server sends the parts; the uploaded file name is only the fallback and the tooltip. */
import { DOC_TYPES } from "./format";
import { t } from "./i18n";
import type { DocumentName, EvidenceRef } from "./types";

type Named = { filename: string; name?: DocumentName | null };

export function docName(d: Named): string {
  const n = d.name;
  if (!n?.who) return d.filename;
  const type = t(n.type === "manual" ? "Entered by hand" : (DOC_TYPES[n.type] ?? n.type));
  return `${n.who}: ${type}${n.n > 1 ? ` (${n.n})` : ""}`;
}

/** Where a value is printed: "Bank Alpha: Price schedule, page 2" or the sheet and cell. */
export function placeName(e: Pick<EvidenceRef, "filename" | "document_name" | "page" | "sheet" | "cell">): string {
  const file = docName({ filename: e.filename, name: e.document_name });
  if (e.page) return t("{file}, page {page}", { file, page: e.page });
  return e.cell ? `${file}, ${e.sheet} ${e.cell}` : file;
}
