import {useState} from "react";
import {useTranslation} from "react-i18next";
import {toast} from "react-hot-toast";
import {Pause, Play, Trash2} from "lucide-react";
import {Download, StatusCode} from "@/models/download.model";
import {formatBytes, formatTimeRelative} from "@/lib/utils";
import {triblerService} from "@/services/tribler.service";
import {isErrorDict} from "@/services/reporting";
import {Button} from "@/components/ui/button";
import {downloadStatusLabel} from "./status";

/**
 * Download list for phone-sized screens: one card per download with big buttons to stop, resume and remove.
 */
export default function MobileList({
    downloads,
    loaded,
    onChanged,
}: {
    downloads: Download[];
    loaded: boolean;
    onChanged: () => void;
}) {
    const {t} = useTranslation();

    if (!loaded) return <p className="p-6 text-center text-muted-foreground">{t("Loading")}</p>;
    if (downloads.length === 0) return <p className="p-6 text-center text-muted-foreground">{t("NoResults")}</p>;

    return (
        <ul className="space-y-3 p-3">
            {downloads.map((download) => (
                <MobileCard key={download.infohash} download={download} onChanged={onChanged} />
            ))}
        </ul>
    );
}

function MobileCard({download, onChanged}: {download: Download; onChanged: () => void}) {
    const {t} = useTranslation();
    const [confirmRemove, setConfirmRemove] = useState(false);
    const [busy, setBusy] = useState(false);

    const stopped = download.status_code === StatusCode.STOPPED || download.status_code === StatusCode.STOPPED_ON_ERROR;
    const error = download.status_code === StatusCode.STOPPED_ON_ERROR;
    const progress = Math.floor(download.progress * 100);
    const downloading = download.status_code === StatusCode.DOWNLOADING && download.progress < 1;

    async function run(action: () => Promise<undefined | {error: any} | boolean>, errorKey: string) {
        setBusy(true);
        const response = await action();
        setBusy(false);
        if (response === undefined || isErrorDict(response)) toast.error(t(errorKey));
        onChanged();
    }

    return (
        <li className="rounded-lg border p-3 space-y-2">
            <div className="break-all font-medium leading-snug">{download.name}</div>

            <div className="h-2 w-full overflow-hidden rounded bg-muted">
                <div
                    className={error ? "h-full bg-red-600" : "h-full bg-tribler"}
                    style={{width: `${error ? 100 : progress}%`}}
                />
            </div>

            <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted-foreground">
                <span className={error ? "text-red-600" : "text-foreground"}>
                    {error ? t("DownloadError") : `${downloadStatusLabel(download.status, t)} ${progress}%`}
                </span>
                <span>{formatBytes(download.size)}</span>
                {!stopped && <span>↓ {formatBytes(download.speed_down)}/s</span>}
                {!stopped && <span>↑ {formatBytes(download.speed_up)}/s</span>}
                {downloading && (
                    <span>
                        {t("ETA")} {formatTimeRelative(download.eta, false)}
                    </span>
                )}
            </div>

            {!confirmRemove ? (
                <div className="flex gap-2 pt-1">
                    {stopped ? (
                        <Button
                            className="h-11 flex-1"
                            disabled={busy}
                            onClick={() => run(() => triblerService.resumeDownload(download.infohash),
                                "ToastErrorDownloadStart")}>
                            <Play className="mr-2 h-5 w-5" />
                            {t("Start")}
                        </Button>
                    ) : (
                        <Button
                            className="h-11 flex-1"
                            variant="secondary"
                            disabled={busy}
                            onClick={() => run(() => triblerService.stopDownload(download.infohash),
                                "ToastErrorDownloadStop")}>
                            <Pause className="mr-2 h-5 w-5" />
                            {t("Stop")}
                        </Button>
                    )}
                    <Button
                        className="h-11 w-14"
                        variant="outline"
                        disabled={busy}
                        aria-label={t("Remove")}
                        onClick={() => setConfirmRemove(true)}>
                        <Trash2 className="h-5 w-5" />
                    </Button>
                </div>
            ) : (
                <div className="space-y-2 rounded bg-muted p-2">
                    <p className="text-sm">{t("RemoveDownloadConfirm", {downloads: 1})}</p>
                    <div className="flex flex-col gap-2">
                        <Button
                            className="h-11"
                            variant="outline"
                            disabled={busy}
                            onClick={() => run(() => triblerService.removeDownload(download.infohash, false),
                                "ToastErrorDownloadRemove")}>
                            {t("RemoveDownload")}
                        </Button>
                        <Button
                            className="h-11"
                            variant="destructive"
                            disabled={busy}
                            onClick={() => run(() => triblerService.removeDownload(download.infohash, true),
                                "ToastErrorDownloadRemove")}>
                            {t("RemoveDownloadData")}
                        </Button>
                        <Button className="h-11" variant="ghost" onClick={() => setConfirmRemove(false)}>
                            {t("Cancel")}
                        </Button>
                    </div>
                </div>
            )}
        </li>
    );
}
