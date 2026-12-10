import {useEffect, useRef, useState} from "react";
import {useTranslation} from "react-i18next";
import QRCode from "qrcode";
import toast from "react-hot-toast";
import {Checkbox} from "@/components/ui/checkbox";
import {Label} from "@/components/ui/label";
import {Input} from "@/components/ui/input";
import {Button} from "@/components/ui/button";
import {triblerService, RemoteAccessStatus} from "@/services/tribler.service";
import {ErrorDict, isErrorDict} from "@/services/reporting";

// Changing phone access is only allowed from this computer (the core refuses it from elsewhere).
const isLocal = ["localhost", "127.0.0.1", "[::1]"].includes(window.location.hostname);

export default function PhoneAccess() {
    const {t} = useTranslation();
    const [status, setStatus] = useState<RemoteAccessStatus | undefined>(undefined);
    const [port, setPort] = useState<string>("");
    const [busy, setBusy] = useState(false);
    const [showKey, setShowKey] = useState(false);
    const canvas = useRef<HTMLCanvasElement>(null);

    const apply = (response: RemoteAccessStatus | undefined | ErrorDict) => {
        if (response === undefined || isErrorDict(response)) {
            toast.error(t("ToastErrorGenNetworkErr"));
            return;
        }
        setStatus(response);
        setPort(String(response.port));
    };

    useEffect(() => {
        triblerService.getRemoteAccess().then(apply);
    }, []);

    const url = status?.urls[0];
    useEffect(() => {
        if (url && canvas.current) QRCode.toCanvas(canvas.current, url, {width: 220, margin: 1});
    }, [url, canvas.current]);

    async function update(changes: {enabled?: boolean; port?: number}) {
        setBusy(true);
        apply(await triblerService.setRemoteAccess(changes));
        setBusy(false);
    }

    return (
        <div className="p-6 w-full max-w-3xl space-y-5">
            <p className="text-sm text-muted-foreground whitespace-pre-line">{t("PhoneAccessIntro")}</p>

            <div className="flex items-center space-x-2">
                <Checkbox
                    id="phone_access"
                    checked={!!status?.enabled}
                    disabled={!status || busy || !isLocal}
                    onCheckedChange={(value) => update({enabled: !!value})}
                />
                <label htmlFor="phone_access" className="text-sm font-medium leading-none">
                    {t("PhoneAccessEnable")}
                </label>
            </div>

            <div className="flex items-center space-x-2">
                <Label className="whitespace-nowrap pr-3">{t("Port")}</Label>
                <Input
                    className="w-32"
                    type="number"
                    min={1024}
                    max={65535}
                    value={port}
                    disabled={!status || busy || !isLocal}
                    onChange={(e) => setPort(e.target.value)}
                />
                <Button
                    variant="outline"
                    size="sm"
                    disabled={!status || busy || !isLocal || port === String(status?.port)}
                    onClick={() => update({port: Number(port)})}>
                    {t("Save")}
                </Button>
            </div>

            {!isLocal && <p className="text-sm text-muted-foreground">{t("PhoneAccessOnlyHere")}</p>}

            {status?.enabled && status.problem === "tailscale_not_found" && (
                <div className="rounded border border-amber-500 p-3 text-sm whitespace-pre-line">
                    {t("PhoneAccessNoTailscale")}{" "}
                    <a className="underline" href="https://tailscale.com/download" target="_blank" rel="noreferrer">
                        tailscale.com/download
                    </a>
                </div>
            )}
            {status?.enabled && status.problem?.startsWith("port_in_use") && (
                <div className="rounded border border-red-500 p-3 text-sm">
                    {t("PhoneAccessPortInUse", {port: status.port})}
                </div>
            )}

            {status?.enabled && url && (
                <div className="space-y-3">
                    <p className="text-sm">{t("PhoneAccessScan")}</p>
                    <canvas ref={canvas} className="rounded bg-white" />
                    <p className="text-sm">{t("PhoneAccessOrOpen")}</p>
                    <code className="block break-all rounded bg-muted p-2 text-xs">
                        {showKey ? url : url.replace(/key=.*/, "key=••••••••")}
                    </code>
                    <div className="flex space-x-2">
                        <Button variant="outline" size="sm" onClick={() => setShowKey(!showKey)}>
                            {showKey ? t("PhoneAccessHideKey") : t("PhoneAccessShowKey")}
                        </Button>
                        <Button
                            variant="outline"
                            size="sm"
                            onClick={() => navigator.clipboard?.writeText(url).then(() => toast.success(t("Copied")))}>
                            {t("Copy")}
                        </Button>
                    </div>
                    <p className="text-xs text-muted-foreground">{t("PhoneAccessKeyWarning")}</p>
                </div>
            )}
        </div>
    );
}
