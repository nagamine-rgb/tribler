import {useEffect, useState} from "react";

// Same breakpoint as Tailwind's "md": below it, the layout is for phones.
const QUERY = "(max-width: 767px)";

export function useIsMobile(): boolean {
    const [mobile, setMobile] = useState(() => window.matchMedia(QUERY).matches);
    useEffect(() => {
        const media = window.matchMedia(QUERY);
        const onChange = () => setMobile(media.matches);
        media.addEventListener("change", onChange);
        return () => media.removeEventListener("change", onChange);
    }, []);
    return mobile;
}
