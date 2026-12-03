// A strip above the workspace of a project in a folder (decision 202): the files on disk are over the server's 2 MB,
// or the browser store failed during a folder scan. The folder stays connected in both cases.
import { TriangleAlertIcon } from "lucide-react";
import { t } from "../i18n";
import { MAX_PROJECT_BYTES } from "../project/files";
import { formatMegabytes } from "./format";
import { useApp } from "./state";

export function FolderNotice() {
  const tooLarge = useApp((s) => s.folder !== null && s.folder.bytes > MAX_PROJECT_BYTES);
  const bytes = useApp((s) => s.folder?.bytes ?? 0);
  const storageError = useApp((s) => s.folder?.storageError ?? null);
  if (!tooLarge && storageError === null) return null;
  return (
    <div
      className="flex flex-col gap-1 border-b bg-warning-soft px-3 py-1.5 text-warning"
      role="status"
      data-testid="folder-notice"
    >
      {tooLarge && (
        <p className="flex items-center gap-3" data-testid="folder-too-large">
          <TriangleAlertIcon className="size-4 shrink-0" aria-hidden="true" />
          {t("folder.tooLarge", {
            megabytes: formatMegabytes(bytes),
            limit: String(MAX_PROJECT_BYTES / (1024 * 1024)),
          })}
        </p>
      )}
      {storageError !== null && (
        <p className="flex items-center gap-3" data-testid="folder-storage-error">
          <TriangleAlertIcon className="size-4 shrink-0" aria-hidden="true" />
          {t("folder.storageError", { error: storageError })}
        </p>
      )}
    </div>
  );
}
