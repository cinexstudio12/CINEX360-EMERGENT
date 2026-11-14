import { useEffect, useState } from "react";
import QRCode from "qrcode";

// A QR code image for any text or link (table cards, vouchers, posters)
export const Qr = ({ value, size = 180, className = "", testId }) => {
  const [src, setSrc] = useState(null);
  useEffect(() => {
    let live = true;
    QRCode.toDataURL(value, { margin: 1, width: size * 2, errorCorrectionLevel: "M" })
      .then((url) => live && setSrc(url)).catch(() => live && setSrc(null));
    return () => { live = false; };
  }, [value, size]);
  return src
    ? <img src={src} width={size} height={size} alt={`QR code for ${value}`} className={`bg-white rounded-lg ${className}`} data-testid={testId} />
    : <div style={{ width: size, height: size }} className={`bg-white/10 rounded-lg ${className}`} />;
};
