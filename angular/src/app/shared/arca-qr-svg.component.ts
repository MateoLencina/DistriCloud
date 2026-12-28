import { Component, computed, input } from '@angular/core';
import qrcode from 'qrcode-generator';

@Component({
  selector: 'app-arca-qr-svg',
  template: `
    @if (qrData(); as qr) {
      <svg
        class="arca-qr"
        [attr.viewBox]="qr.viewBox"
        width="96"
        height="96"
        role="img"
        aria-label="Código QR Fiscal Oficial ARCA"
      >
        <rect width="100%" height="100%" fill="#ffffff" />
        <path [attr.d]="qr.path" fill="#0f172a" />
      </svg>
    }
  `,
  styles: `
    .arca-qr {
      display: block;
      border: 1px solid #cbd5e1;
      border-radius: 4px;
    }
  `,
})
export class ArcaQrSvgComponent {
  readonly url = input.required<string>();

  readonly qrData = computed(() => {
    const target = this.url().trim();
    if (!target) {
      return null;
    }
    const qr = qrcode(0, 'M');
    qr.addData(target);
    qr.make();

    const count = qr.getModuleCount();
    const margin = 2;
    const size = count + margin * 2;
    const commands: string[] = [];

    for (let r = 0; r < count; r++) {
      for (let c = 0; c < count; c++) {
        if (qr.isDark(r, c)) {
          commands.push(`M${c + margin},${r + margin}h1v1h-1z`);
        }
      }
    }
    return {
      viewBox: `0 0 ${size} ${size}`,
      path: commands.join(''),
    };
  });
}
