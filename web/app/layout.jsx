import './style.css';
import 'maplibre-gl/dist/maplibre-gl.css';
export const metadata = {title:'TransitPulse · Route 1'};
export default function Layout({children}) {
  return <html lang="en"><body><header><strong>TransitPulse</strong><nav><a href="/">Rider map</a><a href="/dashboard">Engineering</a></nav></header><main>{children}</main></body></html>;
}
