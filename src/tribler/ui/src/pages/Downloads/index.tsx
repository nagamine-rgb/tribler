import {ActionButtons, ActionMenu} from "./Actions";
import DownloadDetails from "./Details";
import SimpleTable, {getHeader} from "@/components/ui/simple-table";
import {Download, StatusCode} from "@/models/download.model";
import {downloadStatusLabel} from "./status";
import {formatBytes, formatDateTime, formatTimeRelative} from "@/lib/utils";
import {isErrorDict} from "@/services/reporting";
import {triblerService} from "@/services/tribler.service";
import {ColumnDef} from "@tanstack/react-table";
import {Card, CardHeader} from "@/components/ui/card";
import {Input} from "@/components/ui/input";
import {ResizableHandle, ResizablePanel, ResizablePanelGroup} from "@/components/ui/resizable";
import {useCallback, useEffect, useMemo, useRef, useState} from "react";
import {toast} from "react-hot-toast";
import {useTranslation} from "react-i18next";
import {useLocation} from "react-router-dom";
import {useInterval} from "@/hooks/useInterval";
import {useResizeObserver} from "@/hooks/useResizeObserver";
import {ContextMenu, ContextMenuTrigger} from "@/components/ui/context-menu";
import {Button} from "@/components/ui/button";
import {Bot, XIcon} from "lucide-react";
import {EasyTooltip} from "@/components/ui/tooltip";
import {useIsMobile} from "@/hooks/useIsMobile";
import MobileList from "./MobileList";

export const filterAll = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
export const filterDownloading = [3];
export const filterCompleted = [4];
export const filterActive = [0, 1, 2, 3, 4, 7, 8, 9, 10];
export const filterInactive = [5, 6, 11];
export const filterCompletedOrInactive = [4, 5, 6];
export const filterInactiveUnqueued = [5, 6];

const downloadColumns: ColumnDef<Download>[] = [
    {
        accessorKey: "queue_position",
        header: getHeader("#", false, true, false),
        sortingFn: (rowA, rowB) => {
            if (rowA.original.hops < rowB.original.hops) return -1;
            if (rowA.original.hops > rowB.original.hops) return 1;
            if (rowA.original.queue_position == rowB.original.queue_position)
                return (+rowA.original.auto_managed) - (+rowB.original.auto_managed);
            return rowA.original.queue_position - rowB.original.queue_position;
        },
        cell: ({row}) => {
            const {t} = useTranslation();
            if (row.original.queue_position < 0) {
                return (
                    <EasyTooltip
                        content={t("NotInQueue") + (row.original.auto_managed ? (" (" + t("AutoManaged") + ")") : "")}>
                        {row.original.auto_managed ? <Bot /> : <span>*</span>}
                    </EasyTooltip>
                );
            }
            return (
                <EasyTooltip
                    content={t("InQueue", {
                        hops: row.original.hops,
                        queue_position: row.original.queue_position + 1,
                    }) + (row.original.auto_managed ? (" (" + t("AutoManaged") + ")") : "")}>
                    <span className="text-nowrap">{`${row.original.hops}-${row.original.queue_position + 1}`}</span>
                </EasyTooltip>
            );
        },
    },
    {
        accessorKey: "name",
        minSize: 0,
        header: getHeader("Name", true, true, true),
        cell: ({row}) => {
            return <span className="break-all line-clamp-1">{row.original.name}</span>;
        },
    },
    {
        accessorKey: "size",
        header: getHeader("Size"),
        cell: ({row}) => {
            return <span className="text-nowrap">{formatBytes(row.original.size)}</span>;
        },
    },
    {
        accessorKey: "all_time_upload",
        header: getHeader("TotalUp"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            if (row.original.all_time_upload == 0) return <span>-</span>;
            return <span className="text-nowrap">{formatBytes(row.original.all_time_upload)}</span>;
        },
    },
    {
        accessorKey: "all_time_ratio",
        header: getHeader("Ratio"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            if (row.original.all_time_ratio == 0) return <span>-</span>;
            return (
                <span className="text-nowrap">
                    {row.original.all_time_ratio < 0 ? String(`∞`) : row.original.all_time_ratio.toFixed(2)}
                </span>
            );
        },
    },
    {
        accessorKey: "progress",
        header: getHeader("Status"),
        cell: ({row}) => {
            const {t} = useTranslation();
            let progress = row.original.progress * 100;
            let status = t("DownloadStatusProgress", {
                status: downloadStatusLabel(row.original.status, t),
                progress: Math.floor(progress),
            });
            let color = "text-tribler";

            if (row.original.status_code == StatusCode.STOPPED_ON_ERROR) {
                status = t("DownloadError");
                progress = 100;
                color = "text-red-600";
            }

            return (
                <div className="grid">
                    <div className="col-start-1 row-start-1">
                        <Progress progress={progress} color={color} />
                    </div>
                    <div className="text-nowrap px-1 col-start-1 row-start-1 text-black dark:font-mediumnormal text-center align-middle">
                        {status}
                    </div>
                </div>
            );
        },
    },
    {
        accessorKey: "num_seeds",
        header: getHeader("Seeds"),
        cell: ({row}) => {
            const {t} = useTranslation();
            return (
                <EasyTooltip
                    content={[
                        t("ConnectedSeeders", {seeders: row.original.num_connected_seeds}),
                        t("UnconnectedSeeders", {seeders: row.original.num_seeds}),
                    ]}>
                    <span className="text-nowrap">
                        {row.original.num_connected_seeds} ({row.original.num_seeds})
                    </span>
                </EasyTooltip>
            );
        },
    },
    {
        accessorKey: "num_peers",
        header: getHeader("Peers"),
        cell: ({row}) => {
            const {t} = useTranslation();
            return (
                <EasyTooltip
                    content={[
                        t("ConnectedLeechers", {leechers: row.original.num_connected_peers}),
                        t("UnconnectedLeechers", {leechers: row.original.num_peers}),
                    ]}>
                    <span className="text-nowrap">
                        {row.original.num_connected_peers} ({row.original.num_peers})
                    </span>
                </EasyTooltip>
            );
        },
    },
    {
        accessorKey: "speed_down",
        header: getHeader("SpeedDown"),
        cell: ({row}) => {
            return <span className="text-nowrap">{formatBytes(row.original.speed_down)}/s</span>;
        },
    },
    {
        accessorKey: "speed_up",
        header: getHeader("SpeedUp"),
        cell: ({row}) => {
            return <span className="text-nowrap">{formatBytes(row.original.speed_up)}/s</span>;
        },
    },
    {
        accessorKey: "hops",
        header: getHeader("Hops"),
    },
    {
        accessorKey: "eta",
        header: getHeader("ETA"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            if (row.original.progress === 1 || row.original.status_code !== StatusCode.DOWNLOADING)
                return <span>-</span>;
            return <span>{formatTimeRelative(row.original.eta, false)}</span>;
        },
    },
    {
        accessorKey: "destination",
        header: getHeader("Destination"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            return <span>{row.original.destination}</span>;
        },
    },
    {
        accessorKey: "completed_dir",
        header: getHeader("MoveAfterCompletion"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            return <span>{row.original.completed_dir}</span>;
        },
    },
    {
        accessorKey: "last_download",
        header: getHeader("LastDownload"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            if (row.original.last_download == 0) return <span>-</span>;
            return <span>{formatDateTime(row.original.last_download)}</span>;
        },
    },
    {
        accessorKey: "last_upload",
        header: getHeader("LastUpload"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            if (row.original.last_upload == 0) return <span>-</span>;
            return <span>{formatDateTime(row.original.last_upload)}</span>;
        },
    },
    {
        accessorKey: "time_added",
        header: getHeader("AddedOn"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            return <span>{formatDateTime(row.original.time_added)}</span>;
        },
    },
    {
        accessorKey: "time_finished",
        header: getHeader("CompletedOn"),
        meta: {
            hide_by_default: true,
        },
        cell: ({row}) => {
            return <span>{row.original.time_finished > 0 ? formatDateTime(row.original.time_finished) : "-"}</span>;
        },
    },
];

function Progress({progress, color}: {progress: number; color: string}) {
    const ref = useRef<HTMLCanvasElement>(null);
    useEffect(() => {
        if (ref.current) {
            const canvas = ref.current.getContext("2d");
            if (!canvas) {
                return;
            }
            const width = canvas.canvas.width;
            const height = canvas.canvas.height;
            canvas.clearRect(0, 0, width, height);
            canvas.fillStyle = getComputedStyle(canvas.canvas).getPropertyValue("color");
            canvas.fillRect(0, 0, width * (progress / 100), height);
        }
    }, [progress]);
    return (
        <canvas
            ref={ref}
            className={`rounded-sm ${color}`}
            style={{
                height: "calc(var(--user-font-size, 16px) + 7px)",
                width: "100%",
                background: "white",
                border: "1px solid #2f2f2f",
            }}
        />
    );
}

// Last known download list, shared by all download tabs. Switching tabs (or coming back from another page)
// shows this immediately instead of an empty or stale list while the next request is in flight.
let downloadsCache: Download[] | undefined = undefined;

const POLL_INTERVAL_MS = 3000;
// After a user action, the core needs a moment to apply it. Refresh a few times so the change shows up quickly.
const ACTION_REFRESH_DELAYS_MS = [150, 700, 2000];

export default function Downloads({statusFilter}: {statusFilter: number[]}) {
    const {t} = useTranslation();
    const location = useLocation();

    const isMobile = useIsMobile();
    const [filters, setFilters] = useState<{id: string; value: string}[]>([]);
    const [allDownloads, setAllDownloads] = useState<Download[]>(downloadsCache ?? []);
    const [loaded, setLoaded] = useState<boolean>(downloadsCache !== undefined);
    const downloads = useMemo(
        () => allDownloads.filter((download) => statusFilter.includes(download.status_code)),
        [allDownloads, statusFilter]
    );
    const [selectedDownloads, _setSelectedDownloads] = useState<Download[]>([]);
    const [debouncedSelectedDownload, setDebouncedSelectedDownload] = useState<Download | undefined>(undefined);
    const [debounceTimeout, setDebounceTimeout] = useState<ReturnType<typeof setTimeout>>(setTimeout(() => {}, 0));

    // Every request gets a sequence number. A response is dropped if a newer one was already applied,
    // so a slow, older request can never overwrite fresher data.
    const requestSeq = useRef(0);
    const appliedSeq = useRef(0);
    const refreshTimers = useRef<ReturnType<typeof setTimeout>[]>([]);
    const eventRefreshTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

    const selectedDownloadsRef = useRef<Download[]>(selectedDownloads);
    // We need the useCallback hook here to avoid an infinite refresh loop
    const setSelectedDownloads = useCallback(
        (data: Download[]) => {
            selectedDownloadsRef.current = data;
            _setSelectedDownloads(data);
        },
        [_setSelectedDownloads]
    );

    useInterval(() => {
        // Don't keep the core busy while the window is minimized or hidden.
        if (document.hidden) return;
        updateDownloads();
    }, POLL_INTERVAL_MS);

    useEffect(() => {
        updateDownloads();
    }, [location]);

    useEffect(() => {
        const onVisible = () => {
            if (!document.hidden) updateDownloads();
        };
        document.addEventListener("visibilitychange", onVisible);
        return () => {
            document.removeEventListener("visibilitychange", onVisible);
            refreshTimers.current.forEach(clearTimeout);
            clearTimeout(eventRefreshTimer.current);
        };
    }, []);

    useEffect(() => {
        if (selectedDownloads.length != 1){
            clearTimeout(debounceTimeout);
            setDebouncedSelectedDownload(undefined);
            return;
        }

        clearTimeout(debounceTimeout);
        if (debouncedSelectedDownload?.infohash != selectedDownloads[0].infohash) {
            // We might be moving through the list, wait for a little bit before sending a network request.
            setDebounceTimeout(
                setTimeout(() => {
                    if (debouncedSelectedDownload?.infohash != selectedDownloads[0].infohash) {
                        setDebouncedSelectedDownload(selectedDownloads.length > 0 ? selectedDownloads[0] : undefined);
                        updateDownloads([selectedDownloads[0].infohash]);
                    }
                }, 250)
            );
        } else {
            // Something other than the user caused the currently selected download to change, update immediately.
            setDebouncedSelectedDownload(selectedDownloads[0]);
        }
    }, [selectedDownloads]);

    useEffect(() => {
        // Ensure selectedDownloads is updated. This should happen after updateDownloads finishes.
        const infohashes = selectedDownloadsRef.current.map((download) => download.infohash);
        setSelectedDownloads(downloads.filter((download) => infohashes.includes(download.infohash)));
    }, [downloads]);

    async function updateDownloads(infohashes: string[] | undefined = undefined) {
        const selected = selectedDownloadsRef.current;
        let infohash = selected.length === 1 ? selected[0].infohash : "";
        if (infohashes) infohash = infohashes[0] ?? "";

        const seq = ++requestSeq.current;
        // Don't bother the user on error, just try again later.
        const response = await triblerService.getDownloads(infohash, !!infohash, !!infohash, !!infohash);
        if (seq < appliedSeq.current) return;
        if (response !== undefined && !isErrorDict(response)) {
            appliedSeq.current = seq;
            downloadsCache = response;
            setAllDownloads(response);
            setLoaded(true);
        }
        if (triblerService.cliErrors > 0){
            triblerService.emptyCLIStartDownloadErrors().then(r => {
                if (r !== undefined && !isErrorDict(r))
                    r.forEach(m => toast.error(`${t("ToastErrorDownloadStart")} ${m}`));
            });
        }
    }

    function refreshAfterAction() {
        refreshTimers.current.forEach(clearTimeout);
        refreshTimers.current = ACTION_REFRESH_DELAYS_MS.map((delay) => setTimeout(() => updateDownloads(), delay));
    }

    useEffect(() => {
        triblerService.addEventListener("torrent_status_changed", OnEvent);
        triblerService.addEventListener("torrent_finished", OnEvent);
        return () => {
            triblerService.removeEventListener("torrent_status_changed", OnEvent);
            triblerService.removeEventListener("torrent_finished", OnEvent);
        };
    }, []);

    const OnEvent = () => {
        // Any download changed state (started, paused, finished, ...): refresh the list right away.
        // Several events often arrive at once, so they are bundled into a single request.
        clearTimeout(eventRefreshTimer.current);
        eventRefreshTimer.current = setTimeout(() => updateDownloads(), 200);
    };

    // We're not getting resize event for elements within ResizeablePanel, so we track the ResizablePanel itself.
    const parentRect = useResizeObserver({element: document.querySelector("#download-list")});

    if (isMobile) {
        // Phones: big cards and buttons instead of a wide table.
        const nameFilter = (filters.find((filter) => filter.id == "name")?.value ?? "").toLowerCase();
        return (
            <div className="w-full">
                <div className="px-3 pt-3">
                    <Input
                        value={filters.find((filter) => filter.id == "name")?.value ?? ""}
                        placeholder={t("FilterByName")}
                        onChange={(event) => setFilters([{id: "name", value: event.target.value}])}
                    />
                </div>
                <MobileList
                    downloads={downloads.filter((d) => d.name.toLowerCase().includes(nameFilter))}
                    loaded={loaded}
                    onChanged={refreshAfterAction}
                />
            </div>
        );
    }

    return (
        <ResizablePanelGroup direction="vertical">
            <ResizablePanel defaultSize={75} className="min-h-[50px]" id="download-list">
                <div className="space-y-6 min-h-[200px]">
                    <Card className="border-none shadow-none">
                        <CardHeader className="md:flex-row md:justify-between space-y-0 items-center px-4 py-1.5">
                            <div className="flex flex-nowrap items-center">
                                <ActionButtons
                                    selectedDownloads={selectedDownloads.filter(
                                        (d) => d.status_code !== StatusCode.LOADING
                                    )}
                                    onClick={refreshAfterAction}
                                />
                            </div>
                            <div>
                                <div className="relative w-full max-w-sm">
                                    <Input
                                        value={filters.find((filter) => filter.id == "name")?.value}
                                        placeholder={t("FilterByName")}
                                        onChange={(event) => setFilters([{id: "name", value: event.target.value}])}
                                        className="max-w-sm"
                                    />
                                    {filters.find((filter) => filter.id == "name")?.value && (
                                        <Button
                                            type="button"
                                            variant="ghost"
                                            size="icon"
                                            className="absolute right-1 top-1/2 -translate-y-1/2 h-7 w-7 text-gray-500
                                                   hover:text-gray-900 dark:text-gray-400 dark:hover:text-gray-100"
                                            onClick={() => setFilters([{id: "name", value: ""}])}>
                                            <XIcon className="h-4 w-4" />
                                            <span className="sr-only">{t("Clear")}</span>
                                        </Button>
                                    )}
                                </div>
                            </div>
                        </CardHeader>

                        <ContextMenu modal={false}>
                            <ContextMenuTrigger>
                                <SimpleTable
                                    data={downloads}
                                    columns={downloadColumns}
                                    filters={filters}
                                    allowMultiSelect={true}
                                    onSelectedRowsChange={setSelectedDownloads}
                                    onRowDoubleClick={(download) =>
                                        triblerService.openDownloadFolder(download.infohash).then((response) => {
                                            if (response === undefined || isErrorDict(response))
                                                toast.error(t("ToastErrorOpenFolder"));
                                        })
                                    }
                                    style={{
                                        maxHeight: (parentRect?.height ?? 50) - 50,
                                        height: (parentRect?.height ?? 50) - 50,
                                    }}
                                    allowColumnToggle="download-columns"
                                    storeSortingState="download-sorting"
                                    rowId={(row) => row.infohash}
                                    selectOnRightClick={true}
                                    loading={!loaded}
                                />
                            </ContextMenuTrigger>
                            <ActionMenu
                                selectedDownloads={selectedDownloads.filter(
                                    (d) => d.status_code !== StatusCode.LOADING
                                )}
                                onClick={refreshAfterAction}
                            />
                        </ContextMenu>
                    </Card>
                </div>
            </ResizablePanel>
            <ResizableHandle className={`${selectedDownloads.length == 1 ? "flex" : "hidden"}`} />
            <ResizablePanel defaultSize={25} className={`${selectedDownloads.length == 1 ? "flex" : "hidden"}`}>
                <DownloadDetails download={debouncedSelectedDownload} />
            </ResizablePanel>
        </ResizablePanelGroup>
    );
}
