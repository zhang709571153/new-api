/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.

For commercial licensing, please contact support@quantumnous.com
*/
import { AudioLines, Video } from 'lucide-react'
import { useId } from 'react'

import {
  GEMINI_COLOR_ICON_PATH,
  isVideoModelName,
  REALYU_WORDMARK_PATH,
  type SetupClientKey,
  type SetupOsKey,
  WORKBUDDY_ICON_PATH,
} from '@/lib/realyu-brand'
import { getLobeIcon } from '@/lib/lobe-icon'
import { cn } from '@/lib/utils'

interface RealYuWordmarkProps {
  src?: string
  alt?: string
  className?: string
}

/**
 * Crops only the built-in RealYu wordmark PNG (1757x382 -> 1505x285) at
 * presentation time so only the crisp blue stencil "RealYu" mark is shown,
 * matching Sub2API's SiteLogo.vue 1:1 while preserving custom site logos.
 */
export function RealYuWordmark({
  src = REALYU_WORDMARK_PATH,
  alt,
  className,
}: RealYuWordmarkProps) {
  const rawId = useId().replaceAll(':', '')
  const clipId = `realyu-wordmark-clip-${rawId}`

  return (
    <svg
      xmlns='http://www.w3.org/2000/svg'
      viewBox='0 0 1505 285'
      width={1505}
      height={285}
      preserveAspectRatio='xMidYMid meet'
      role={alt ? 'img' : undefined}
      aria-label={alt || undefined}
      aria-hidden={alt ? undefined : true}
      data-logo-src={src}
      className={cn('block h-7 w-auto max-w-full overflow-hidden', className)}
    >
      <defs>
        <clipPath id={clipId}>
          <rect width='1505' height='285' />
        </clipPath>
      </defs>
      <image
        href={src}
        width='1757'
        height='382'
        clipPath={`url(#${clipId})`}
      />
    </svg>
  )
}

interface IconSvgSpec {
  viewBox: string
  color?: string
  paths: string[]
}

const SPECIFIC_MODEL_ICONS: Record<string, IconSvgSpec> = {
  openai: {
    viewBox: '0 0 24 24',
    paths: [
      'M22.282 9.821a5.985 5.985 0 0 0-.516-4.91 6.046 6.046 0 0 0-6.51-2.9A6.065 6.065 0 0 0 4.981 4.18a5.985 5.985 0 0 0-3.998 2.9 6.046 6.046 0 0 0 .743 7.097 5.98 5.98 0 0 0 .51 4.911 6.051 6.051 0 0 0 6.515 2.9A5.985 5.985 0 0 0 13.26 24a6.056 6.056 0 0 0 5.772-4.206 5.99 5.99 0 0 0 3.997-2.9 6.056 6.056 0 0 0-.747-7.073zM13.26 22.43a4.476 4.476 0 0 1-2.876-1.04l.141-.081 4.779-2.758a.795.795 0 0 0 .392-.681v-6.737l2.02 1.168a.071.071 0 0 1 .038.052v5.583a4.504 4.504 0 0 1-4.494 4.494zM3.6 18.304a4.47 4.47 0 0 1-.535-3.014l.142.085 4.783 2.759a.771.771 0 0 0 .78 0l5.843-3.369v2.332a.08.08 0 0 1-.033.062L9.74 19.95a4.5 4.5 0 0 1-6.14-1.646zM2.34 7.896a4.485 4.485 0 0 1 2.366-1.973V11.6a.766.766 0 0 0 .388.676l5.815 3.355-2.02 1.168a.076.076 0 0 1-.071 0l-4.83-2.786A4.504 4.504 0 0 1 2.34 7.872zm16.597 3.855l-5.833-3.387L15.119 7.2a.076.076 0 0 1 .071 0l4.83 2.791a4.494 4.494 0 0 1-.676 8.105v-5.678a.79.79 0 0 0-.407-.667zm2.01-3.023l-.141-.085-4.774-2.782a.776.776 0 0 0-.785 0L9.409 9.23V6.897a.066.066 0 0 1 .028-.061l4.83-2.787a4.5 4.5 0 0 1 6.68 4.66zm-12.64 4.135l-2.02-1.164a.08.08 0 0 1-.038-.057V6.075a4.5 4.5 0 0 1 7.375-3.453l-.142.08L8.704 5.46a.795.795 0 0 0-.393.681zm1.097-2.365l2.602-1.5 2.607 1.5v2.999l-2.597 1.5-2.607-1.5z',
    ],
  },
  anthropic: {
    viewBox: '0 0 16 16',
    color: '#D97757',
    paths: [
      'm3.127 10.604 3.135-1.76.053-.153-.053-.085H6.11l-.525-.032-1.791-.048-1.554-.065-1.505-.08-.38-.081L0 7.832l.036-.234.32-.214.455.04 1.009.069 1.513.105 1.097.064 1.626.17h.259l.036-.105-.089-.065-.068-.064-1.566-1.062-1.695-1.121-.887-.646-.48-.327-.243-.306-.104-.67.435-.48.585.04.15.04.593.456 1.267.981 1.654 1.218.242.202.097-.068.012-.049-.109-.181-.9-1.626-.96-1.655-.428-.686-.113-.411a2 2 0 0 1-.068-.484l.496-.674L4.446 0l.662.089.279.242.411.94.666 1.48 1.033 2.014.302.597.162.553.06.17h.105v-.097l.085-1.134.157-1.392.154-1.792.052-.504.25-.605.497-.327.387.186.319.456-.045.294-.19 1.23-.37 1.93-.243 1.29h.142l.161-.16.654-.868 1.097-1.372.484-.545.565-.601.363-.287h.686l.505.751-.226.775-.707.895-.585.759-.839 1.13-.524.904.048.072.125-.012 1.897-.403 1.024-.186 1.223-.21.553.258.06.263-.218.536-1.307.323-1.533.307-2.284.54-.028.02.032.04 1.029.098.44.024h1.077l2.005.15.525.346.315.424-.053.323-.807.411-3.631-.863-.872-.218h-.12v.073l.726.71 1.331 1.202 1.667 1.55.084.383-.214.302-.226-.032-1.464-1.101-.565-.497-1.28-1.077h-.084v.113l.295.432 1.557 2.34.08.718-.112.234-.404.141-.444-.08-.911-1.28-.94-1.44-.759-1.291-.093.053-.448 4.821-.21.246-.484.186-.403-.307-.214-.496.214-.98.258-1.28.21-1.016.19-1.263.112-.42-.008-.028-.092.012-.953 1.307-1.448 1.957-1.146 1.227-.274.109-.477-.247.045-.44.266-.39 1.586-2.018.956-1.25.617-.723-.004-.105h-.036l-4.212 2.736-.75.096-.324-.302.04-.496.154-.162 1.267-.871z',
    ],
  },
  deepseek: {
    viewBox: '0 0 24 24',
    color: '#4D6BFE',
    paths: [
      'M23.748 4.651c-.254-.124-.364.113-.512.233-.051.04-.094.09-.137.137-.372.397-.806.657-1.373.626-.829-.046-1.537.214-2.163.848-.133-.782-.575-1.248-1.247-1.548-.352-.155-.708-.311-.955-.65-.172-.24-.219-.509-.305-.774-.055-.16-.11-.323-.293-.35-.2-.031-.278.136-.356.276-.313.572-.434 1.202-.422 1.84.027 1.436.633 2.58 1.838 3.393.137.094.172.187.129.323-.082.28-.18.553-.266.833-.055.179-.137.218-.328.14a5.5 5.5 0 0 1-1.737-1.179c-.857-.828-1.631-1.743-2.597-2.46a12 12 0 0 0-.689-.47c-.985-.957.13-1.743.387-1.836.27-.098.094-.433-.778-.428-.872.003-1.67.295-2.687.685a3 3 0 0 1-.465.136a9.6 9.6 0 0 0-2.883-.101c-1.885.21-3.39 1.1-4.497 2.622C.082 8.776-.231 10.854.152 13.02c.403 2.284 1.568 4.175 3.36 5.653 1.857 1.533 3.997 2.284 6.438 2.14 1.482-.085 3.132-.284 4.994-1.86.47.234.962.328 1.78.398.629.058 1.235-.031 1.705-.129.735-.155.684-.836.418-.961-2.155-1.004-1.682-.595-2.112-.926 1.095-1.295 2.768-3.598 3.284-6.733.05-.346.115-.834.108-1.114-.004-.171.035-.238.23-.257a4.2 4.2 0 0 0 1.545-.475c1.397-.763 1.96-2.016 2.093-3.517.02-.23-.004-.467-.247-.588M11.58 18.168c-2.088-1.642-3.101-2.183-3.52-2.16-.39.024-.32.472-.234.763.09.288.207.487.371.74.114.167.192.416-.113.603-.673.416-1.842-.14-1.897-.168-1.361-.801-2.5-1.86-3.301-3.306-.775-1.393-1.225-2.888-1.299-4.482-.02-.385.094-.522.477-.592a4.7 4.7 0 0 1 1.53-.038c2.131.311 3.946 1.264 5.467 2.774.868.86 1.525 1.887 2.202 2.89.72 1.066 1.494 2.082 2.48 2.915.348.291.626.513.892.677-.802.09-2.14.109-3.055-.615zm1.001-6.44a.306.306 0 0 1 .415-.287a.3.3 0 0 1 .113.074a.3.3 0 0 1 .086.214c0 .17-.136.307-.308.307a.303.303 0 0 1-.306-.307m3.11 1.596c-.2.081-.4.151-.591.16a1.25 1.25 0 0 1-.798-.254c-.274-.23-.47-.358-.551-.758a1.7 1.7 0 0 1 .015-.588c.07-.327-.007-.537-.238-.727-.188-.156-.426-.199-.689-.199a.6.6 0 0 1-.254-.078a.253.253 0 0 1-.114-.358a1 1 0 0 1 .192-.21c.356-.202.767-.136 1.146.016.352.144.618.408 1.001.782.392.451.462.576.685.915.176.264.336.536.446.848.066.194-.02.353-.25.45',
    ],
  },
  bytedance: {
    viewBox: '0 0 24 24',
    color: '#325AB4',
    paths: [
      'M14.944 18.587l-1.704-.445V10.01l1.824-.462c1-.254 1.84-.461 1.88-.453.032 0 .056 2.235.056 4.972v4.973l-.176-.008c-.104 0-.952-.207-1.88-.446z',
      'M7 16.542c0-2.736.024-4.98.064-4.98.032-.008.872.2 1.88.454l1.816.461-.016 4.05-.024 4.049-1.632.422c-.896.23-1.736.445-1.856.469L7 21.523v-4.98z',
      'M19.24 12.477c0-9.03.008-9.515.144-9.475.072.024.784.207 1.576.406.792.207 1.576.405 1.744.445l.296.08-.016 8.56-.024 8.568-1.624.414c-.888.23-1.728.437-1.856.47l-.24.055v-9.523z',
      'M1 12.509c0-4.678.024-8.505.064-8.505.032 0 .872.207 1.872.454l1.824.461v7.582c0 4.16-.016 7.574-.032 7.574-.024 0-.872.215-1.88.47L1 21.013v-8.505z',
    ],
  },
  doubao: {
    viewBox: '0 0 24 24',
    color: '#1C64F2',
    paths: [
      'M5.31 15.756c.172-3.75 1.883-5.999 2.549-6.739-3.26 2.058-5.425 5.658-6.358 8.308v1.12C1.501 21.513 4.226 24 7.59 24a6.59 6.59 0 002.2-.375c.353-.12.7-.248 1.039-.378.913-.899 1.65-1.91 2.243-2.992-4.877 2.431-7.974.072-7.763-4.5l.002.001z',
      'M22.57 10.283c-1.212-.901-4.109-2.404-7.397-2.8.295 3.792.093 8.766-2.1 12.773a12.782 12.782 0 01-2.244 2.992c3.764-1.448 6.746-3.457 8.596-5.219 2.82-2.683 3.353-5.178 3.361-6.66a2.737 2.737 0 00-.216-1.084v-.002zM14.303 1.867C12.955.7 11.248 0 9.39 0 7.532 0 5.883.677 4.545 1.807 2.791 3.29 1.627 5.557 1.5 8.125v9.201c.932-2.65 3.097-6.25 6.357-8.307.5-.318 1.025-.595 1.569-.829 1.883-.801 3.878-.932 5.746-.706-.222-2.83-.718-5.002-.87-5.617h.001z',
      'M17.305 4.961a199.47 199.47 0 01-1.08-1.094c-.202-.213-.398-.419-.586-.622l-1.333-1.378c.151.615.648 2.786.869 5.617 3.288.395 6.185 1.898 7.396 2.8-1.306-1.275-3.475-3.487-5.266-5.323z',
    ],
  },
  kling: {
    viewBox: '0 0 24 24',
    color: '#08B681',
    paths: [
      'M5.493 21.234c-1.112-1.451-1.109-4.263-.081-7.459l-4.557-2.63a1.683 1.683 0 01-.85-1.304 1.505 1.505 0 01.08-.622 13.18 13.18 0 011.037-2.255c3.476-6.02 10.916-8.23 16.619-4.938.46.266.82.67 1.081 1.184.785 1.545.685 4.096-.234 6.954l4.557 2.631c.339.196.596.492.736.832a1.53 1.53 0 01.034 1.093 13.146 13.146 0 01-1.037 2.255c-3.476 6.02-10.916 8.23-16.619 4.938a2.6 2.6 0 01-.766-.68zm11.096-6.615c-2.073 3.591-5.808 5.316-8.343 3.852-1.267-.731-1.994-2.122-2.145-3.778-.095-1.035.036-2.173.4-3.32.217-.684.517-1.37.902-2.039l.008-.014c2.073-3.59 5.808-5.315 8.343-3.852.633.366 1.13.895 1.49 1.54.986 1.772.922 4.415-.285 6.914-.111.23-.232.457-.362.683l-.008.014z',
    ],
  },
  hailuo: {
    viewBox: '0 0 24 24',
    color: '#E9405D',
    paths: [
      'M24 12C24 5.373 18.6-.017 11.97 0 5.39.017.015 5.39 0 11.97-.017 18.6 5.373 24 12 24h7.885a4.108 4.108 0 004.108-4.108V12.4c.004-.133.007-.266.007-.4zM5.829 18.664c-1.91-1.63-3.088-4.24-3.033-6.9.004-.186.013-.372.03-.558v-.012c.277-3.174 2.327-6.134 5.2-7.509 2.874-1.375 6.466-1.112 9.11.664 2.644 1.777 4.243 5.004 4.056 8.184a11.38 11.38 0 01-.329 2.063c-.066.27-.147.549-.338.75-.19.201-.524.295-.75.134-.216-.154-.248-.456-.266-.72-.15-2.134-.72-4.335-2.162-5.915A6.636 6.636 0 0013.1 6.743a6.858 6.858 0 00-4.577 1.252c-1.099.787-1.962 1.914-2.38 3.2-.416 1.285-.374 2.726.175 3.962a5.24 5.24 0 001.9 2.24c1.467.963 3.475 1.1 5 .23 1.524-.87 2.435-2.758 2.047-4.47-.389-1.712-2.124-3.047-3.87-2.866-.266.027-.648-.002-.657-.27-.008-.207.241-.316.445-.353 1.771-.318 3.67.582 4.64 2.097.973 1.515 1.022 3.544.229 5.16-.794 1.615-2.37 2.795-4.118 3.221-2.357.575-4.491-.105-6.103-1.482h-.002z',
    ],
  },
  minimax: {
    viewBox: '0 0 24 24',
    color: '#F23F5D',
    paths: [
      'M16.278 2c1.156 0 2.093.927 2.093 2.07v12.501a.74.74 0 00.744.709.74.74 0 00.743-.709V9.099a2.06 2.06 0 012.071-2.049A2.06 2.06 0 0124 9.1v6.561a.649.649 0 01-.652.645.649.649 0 01-.653-.645V9.1a.762.762 0 00-.766-.758.762.762 0 00-.766.758v7.472a2.037 2.037 0 01-2.048 2.026 2.037 2.037 0 01-2.048-2.026v-12.5a.785.785 0 00-.788-.753.785.785 0 00-.789.752l-.001 15.904A2.037 2.037 0 0113.441 22a2.037 2.037 0 01-2.048-2.026V18.04c0-.356.292-.645.652-.645.36 0 .652.289.652.645v1.934c0 .263.142.506.372.638.23.131.514.131.744 0a.734.734 0 00.372-.638V4.07c0-1.143.937-2.07 2.093-2.07zm-5.674 0c1.156 0 2.093.927 2.093 2.07v11.523a.648.648 0 01-.652.645.648.648 0 01-.652-.645V4.07a.785.785 0 00-.789-.78.785.785 0 00-.789.78v14.013a2.06 2.06 0 01-2.07 2.048 2.06 2.06 0 01-2.071-2.048V9.1a.762.762 0 00-.766-.758.762.762 0 00-.766.758v3.8a2.06 2.06 0 01-2.071 2.049A2.06 2.06 0 010 12.9v-1.378c0-.357.292-.646.652-.646.36 0 .653.29.653.646V12.9c0 .418.343.757.766.757s.766-.339.766-.757V9.099a2.06 2.06 0 012.07-2.048 2.06 2.06 0 012.071 2.048v8.984c0 .419.343.758.767.758.423 0 .766-.339.766-.758V4.07c0-1.143.937-2.07 2.093-2.07z',
    ],
  },
  qwen: {
    viewBox: '0 0 24 24',
    color: '#615EFF',
    paths: [
      'M12.604 1.34c.393.69.784 1.382 1.174 2.075a.18.18 0 00.157.091h5.552c.174 0 .322.11.446.327l1.454 2.57c.19.337.24.478.024.837-.26.43-.513.864-.76 1.3l-.367.658c-.106.196-.223.28-.04.512l2.652 4.637c.172.301.111.494-.043.77-.437.785-.882 1.564-1.335 2.34-.159.272-.352.375-.68.37-.777-.016-1.552-.01-2.327.016a.099.099 0 00-.081.05 575.097 575.097 0 01-2.705 4.74c-.169.293-.38.363-.725.364-.997.003-2.002.004-3.017.002a.537.537 0 01-.465-.271l-1.335-2.323a.09.09 0 00-.083-.049H4.982c-.285.03-.553-.001-.805-.092l-1.603-2.77a.543.543 0 01-.002-.54l1.207-2.12a.198.198 0 000-.197 550.951 550.951 0 01-1.875-3.272l-.79-1.395c-.16-.31-.173-.496.095-.965.465-.813.927-1.625 1.387-2.436.132-.234.304-.334.584-.335a338.3 338.3 0 012.589-.001.124.124 0 00.107-.063l2.806-4.895a.488.488 0 01.422-.246c.524-.001 1.053 0 1.583-.006L11.704 1c.341-.003.724.032.9.34zm-3.432.403a.06.06 0 00-.052.03L6.254 6.788a.157.157 0 01-.135.078H3.253c-.056 0-.07.025-.041.074l5.81 10.156c.025.042.013.062-.034.063l-2.795.015a.218.218 0 00-.2.116l-1.32 2.31c-.044.078-.021.118.068.118l5.716.008c.046 0 .08.02.104.061l1.403 2.454c.046.081.092.082.139 0l5.006-8.76.783-1.382a.055.055 0 01.096 0l1.424 2.53a.122.122 0 00.107.062l2.763-.02a.04.04 0 00.035-.02.041.041 0 000-.04l-2.9-5.086a.108.108 0 010-.113l.293-.507 1.12-1.977c.024-.041.012-.062-.035-.062H9.2c-.059 0-.073-.026-.043-.077l1.434-2.505a.107.107 0 000-.114L9.225 1.774a.06.06 0 00-.053-.031zm6.29 8.02c.046 0 .058.02.034.06l-.832 1.465-2.613 4.585a.056.056 0 01-.05.029.058.058 0 01-.05-.029L8.498 9.841c-.02-.034-.01-.052.028-.054l.216-.012 6.722-.012z',
    ],
  },
  grok: {
    viewBox: '0 0 24 24',
    paths: [
      'M9.27 15.29l7.978-5.897c.391-.29.95-.177 1.137.272.98 2.369.542 5.215-1.41 7.169-1.951 1.954-4.667 2.382-7.149 1.406l-2.711 1.257c3.889 2.661 8.611 2.003 11.562-.953 2.341-2.344 3.066-5.539 2.388-8.42l.006.007c-.983-4.232.242-5.924 2.75-9.383.06-.082.12-.164.179-.248l-3.301 3.305v-.01L9.267 15.292M7.623 16.723c-2.792-2.67-2.31-6.801.071-9.184 1.761-1.763 4.647-2.483 7.166-1.425l2.705-1.25a7.808 7.808 0 00-1.829-1A8.975 8.975 0 005.984 5.83c-2.533 2.536-3.33 6.436-1.962 9.764 1.022 2.487-.653 4.246-2.34 6.022-.599.63-1.199 1.259-1.682 1.925l7.62-6.815',
    ],
  },
  kimi: {
    viewBox: '0 0 24 24',
    paths: [
      'M21.765.351C22.998.351 24 1.353 24 2.586S22.998 4.82 21.765 4.82h-1.974c-.15 0-.26-.12-.26-.26V2.586A2.237 2.237 0 0 1 21.765.35M9.41 13.388l8.447-8.377c.16-.16.07-.471-.14-.471h-4.55s-.1.02-.14.06l-9.099 9.029c-.14.14-.35.02-.35-.21V4.81c0-.15-.1-.27-.221-.27H.22c-.12 0-.22.12-.22.27v18.57c0 .15.1.27.22.27h3.137c.12 0 .22-.12.22-.27v-3.79c0-.08.03-.16.08-.21l2.826-2.796c.07-.07.16-.08.241-.03l7.546 5.551a8.9 8.9 0 0 0 4.018 1.493c.12.01.23-.11.23-.27V19.76c0-.14-.08-.25-.19-.26a5.8 5.8 0 0 1-2.355-.942l-6.533-4.73c-.14-.09-.15-.32-.03-.441',
    ],
  },
  zhipu: {
    viewBox: '0 0 24 24',
    color: '#3859FF',
    paths: [
      'M11.991 23.503a.24.24 0 00-.244.248.24.24 0 00.244.249.24.24 0 00.245-.249.24.24 0 00-.22-.247l-.025-.001zM9.671 5.365a1.697 1.697 0 011.099 2.132l-.071.172-.016.04-.018.054c-.07.16-.104.32-.104.498-.035.71.47 1.279 1.186 1.314h.366c1.309.053 2.338 1.173 2.286 2.523-.052 1.332-1.152 2.38-2.478 2.327h-.174c-.715.018-1.274.64-1.239 1.368 0 .124.018.23.053.337.209.373.54.658.96.8.75.23 1.517-.125 1.9-.782l.018-.035c.402-.64 1.17-.96 1.92-.711.854.284 1.378 1.226 1.099 2.167a1.661 1.661 0 01-2.077 1.102 1.711 1.711 0 01-.907-.711l-.017-.035c-.2-.323-.463-.58-.851-.711l-.056-.018a1.646 1.646 0 00-1.954.746 1.66 1.66 0 01-1.065.764 1.677 1.677 0 01-1.989-1.279c-.209-.906.332-1.83 1.257-2.043a1.51 1.51 0 01.296-.035h.018c.68-.071 1.151-.622 1.116-1.333a1.307 1.307 0 00-.227-.693 2.515 2.515 0 01-.366-1.403 2.39 2.39 0 01.366-1.208c.14-.195.21-.444.227-.693.018-.71-.506-1.261-1.186-1.332l-.07-.018a1.43 1.43 0 01-.299-.07l-.05-.019a1.7 1.7 0 01-1.047-2.114 1.68 1.68 0 012.094-1.101zm-5.575 10.11c.26-.264.639-.367.994-.27.355.096.633.379.728.74.095.362-.007.748-.267 1.013-.402.41-1.053.41-1.455 0a1.062 1.062 0 010-1.482zm14.845-.294c.359-.09.738.024.992.297.254.274.344.665.237 1.025-.107.36-.396.634-.756.718-.551.128-1.1-.22-1.23-.781a1.05 1.05 0 01.757-1.26zm-.064-4.39c.314.32.49.753.49 1.206 0 .452-.176.886-.49 1.206-.315.32-.74.5-1.185.5-.444 0-.87-.18-1.184-.5a1.727 1.727 0 010-2.412 1.654 1.654 0 012.369 0zm-11.243.163c.364.484.447 1.128.218 1.691a1.665 1.665 0 01-2.188.923c-.855-.36-1.26-1.358-.907-2.228a1.68 1.68 0 011.33-1.038c.593-.08 1.183.169 1.547.652zm11.545-4.221c.368 0 .708.2.892.524.184.324.184.724 0 1.048a1.026 1.026 0 01-.892.524c-.568 0-1.03-.47-1.03-1.048 0-.579.462-1.048 1.03-1.048zm-14.358 0c.368 0 .707.2.891.524.184.324.184.724 0 1.048a1.026 1.026 0 01-.891.524c-.569 0-1.03-.47-1.03-1.048 0-.579.461-1.048 1.03-1.048zm10.031-1.475c.925 0 1.675.764 1.675 1.706s-.75 1.705-1.675 1.705-1.674-.763-1.674-1.705c0-.942.75-1.706 1.674-1.706z',
    ],
  },
  magi: {
    viewBox: '0 0 24 24',
    color: '#F59E0B',
    paths: [
      'M4 3h16a1 1 0 01.78 1.625L14.08 12l6.7 7.375A1 1 0 0120 21H4a1 1 0 01-.78-1.625L9.92 12 3.22 4.625A1 1 0 014 3zm2.3 2l5.7 6.27L17.7 5H6.3zm5.7 8.73L6.3 19h11.4L12 13.73z',
    ],
  },
}

function resolveSpecificIconKey(
  model?: string,
  provider?: string
):
  | keyof typeof SPECIFIC_MODEL_ICONS
  | 'gemini'
  | 'video'
  | 'audio'
  | 'midjourney'
  | 'pixverse'
  | 'vidu'
  | 'suno'
  | null {
  if (provider) {
    const p = provider.trim().toLowerCase()
    if (p === 'openai' || p === 'chatgpt') return 'openai'
    if (p === 'anthropic' || p === 'claude') return 'anthropic'
    if (p === 'gemini' || p === 'google') return 'gemini'
    if (p === 'deepseek') return 'deepseek'
    if (p === 'video') return 'video'
    if (p === 'audio' || p === 'music') return 'audio'
    if (p === 'suno') return 'suno'
    if (p === 'midjourney' || p === 'mj') return 'midjourney'
    if (p === 'pixverse') return 'pixverse'
    if (p === 'vidu') return 'vidu'
    if (p === 'bytedance' || p === 'seedance') return 'bytedance'
    if (p === 'doubao') return 'doubao'
    if (p === 'kling') return 'kling'
    if (p === 'hailuo') return 'hailuo'
    if (p === 'minimax') return 'minimax'
    if (p === 'qwen' || p === 'wan') return 'qwen'
    if (p === 'grok' || p === 'xai') return 'grok'
    if (p === 'kimi' || p === 'moonshot') return 'kimi'
    if (p === 'zhipu' || p === 'glm') return 'zhipu'
  }
  const m = (model || '').trim().toLowerCase()
  if (!m) return null
  if (
    m.includes('gemini') ||
    m.includes('gemma') ||
    m.includes('imagen-') ||
    m.includes('veo-')
  ) {
    return 'gemini'
  }
  if (m.includes('claude')) return 'anthropic'
  if (m.includes('deepseek')) return 'deepseek'
  if (m.includes('midjourney') || m.startsWith('mj-') || m.startsWith('mj_')) {
    return 'midjourney'
  }
  if (m.includes('pixverse')) return 'pixverse'
  if (m.includes('vidu')) return 'vidu'
  if (m.includes('suno')) return 'suno'
  if (
    m.startsWith('gpt') ||
    m.startsWith('o1') ||
    m.startsWith('o3') ||
    m.startsWith('o4') ||
    m.includes('chatgpt') ||
    m.includes('dall-e') ||
    m.includes('whisper') ||
    m.includes('tts-') ||
    m.includes('text-embedding') ||
    m.includes('sora')
  ) {
    return 'openai'
  }
  if (
    m.includes('seedance') ||
    m.includes('seedream') ||
    m.includes('jimeng') ||
    m.includes('bytedance')
  ) {
    return 'bytedance'
  }
  if (m.includes('doubao')) return 'doubao'
  if (m.includes('kling')) return 'kling'
  if (m.includes('hailuo')) return 'hailuo'
  if (m.includes('minimax') || m.includes('abab')) return 'minimax'
  if (
    m.includes('qwen') ||
    m.includes('qwq') ||
    m.includes('happywan') ||
    /^wan\d*(?:[.-]|$)/.test(m) ||
    m.includes('/wan') ||
    m.includes('wanx')
  ) {
    return 'qwen'
  }
  if (
    m.includes('suno') ||
    m.includes('yue2') ||
    m.includes('transcribe') ||
    m.includes('speech') ||
    m.includes('sensevoice') ||
    m.includes('realyu-asr')
  ) {
    return 'audio'
  }
  if (m.includes('grok')) return 'grok'
  if (m.includes('kimi') || m.includes('moonshot')) return 'kimi'
  if (
    m.includes('glm') ||
    m.includes('zhipu') ||
    m.includes('cogview') ||
    m.includes('cogvideo')
  ) {
    return 'zhipu'
  }
  if (/^magi(?:-|\d|$)/.test(m) || m.includes('/magi-')) return 'magi'
  if (isVideoModelName(m)) return 'video'
  return null
}

/**
 * Reports whether the model/provider has a first-party brand mapping in this
 * app. Plugin icons describe a transport or capability and can be generic
 * (for example, a video plugin may expose a Sora icon for several vendors),
 * so callers should prefer this mapping before using a plugin icon fallback.
 */
// This helper is intentionally exported with the icon component module so all
// model-brand consumers share the exact same resolution rules.
// eslint-disable-next-line react/only-export-components
export function hasModelBrandIcon(
  model?: string,
  provider?: string
): boolean {
  return resolveSpecificIconKey(model, provider) !== null
}

interface ModelBrandIconProps {
  model?: string
  provider?: string
  size?: number | string
  className?: string
}

export function ModelBrandIcon({
  model,
  provider,
  size = 18,
  className,
}: ModelBrandIconProps) {
  const px = typeof size === 'number' ? `${size}px` : size
  const key = resolveSpecificIconKey(model, provider)

  if (key === 'gemini') {
    return (
      <img
        src={GEMINI_COLOR_ICON_PATH}
        alt=''
        aria-hidden='true'
        style={{ width: px, height: px }}
        className={cn('shrink-0 object-contain', className)}
      />
    )
  }

  if (key === 'video') {
    return (
      <Video
        aria-hidden='true'
        style={{ width: px, height: px }}
        className={cn('shrink-0 text-sky-600 dark:text-sky-400', className)}
      />
    )
  }

  if (key === 'audio') {
    return (
      <AudioLines
        aria-hidden='true'
        style={{ width: px, height: px }}
        className={cn('shrink-0 text-violet-600 dark:text-violet-400', className)}
      />
    )
  }

  if (
    key === 'midjourney' ||
    key === 'pixverse' ||
    key === 'vidu' ||
    key === 'suno'
  ) {
    let iconName = 'Suno'
    if (key === 'midjourney') iconName = 'Midjourney'
    else if (key === 'pixverse') iconName = 'PixVerse.Color'
    else if (key === 'vidu') iconName = 'Vidu.Color'
    return (
      <span
        aria-hidden='true'
        style={{ width: px, height: px }}
        className={cn('inline-flex shrink-0 items-center', className)}
      >
        {getLobeIcon(iconName, typeof size === 'number' ? size : 18)}
      </span>
    )
  }

  if (key && SPECIFIC_MODEL_ICONS[key]) {
    const spec = SPECIFIC_MODEL_ICONS[key]
    return (
      <svg
        xmlns='http://www.w3.org/2000/svg'
        viewBox={spec.viewBox}
        fill='currentColor'
        fillRule='evenodd'
        aria-hidden='true'
        style={{
          width: px,
          height: px,
          color: spec.color,
        }}
        className={cn(
          'shrink-0',
          !spec.color && 'text-foreground',
          className
        )}
      >
        {spec.paths.map((d) => (
          <path key={d.slice(0, 32)} d={d} />
        ))}
      </svg>
    )
  }

  const fallbackLetter = (model || provider || 'M')
    .trim()
    .charAt(0)
    .toUpperCase()
  return (
    <span
      aria-hidden='true'
      style={{ width: px, height: px }}
      className={cn(
        'inline-flex shrink-0 items-center justify-center rounded bg-gradient-to-br from-sky-500 to-indigo-500 text-[10px] font-semibold text-white',
        className
      )}
    >
      {fallbackLetter}
    </span>
  )
}

interface SetupClientIconProps {
  client: SetupClientKey | string
  size?: number | string
  className?: string
}

export function SetupClientIcon({
  client,
  size = 16,
  className,
}: SetupClientIconProps) {
  const px = typeof size === 'number' ? `${size}px` : size
  const normalized = client.trim().toLowerCase()

  if (
    normalized === 'codex' ||
    normalized === 'chatgpt' ||
    normalized === 'openai'
  ) {
    return (
      <ModelBrandIcon provider='openai' size={size} className={className} />
    )
  }
  if (normalized === 'claude' || normalized === 'anthropic') {
    return (
      <ModelBrandIcon provider='anthropic' size={size} className={className} />
    )
  }
  if (normalized === 'antigravity' || normalized === 'gemini') {
    return (
      <ModelBrandIcon provider='gemini' size={size} className={className} />
    )
  }
  if (normalized === 'workbuddy') {
    return (
      <img
        src={WORKBUDDY_ICON_PATH}
        alt=''
        aria-hidden='true'
        style={{ width: px, height: px }}
        className={cn('shrink-0 object-contain', className)}
      />
    )
  }
  return null
}

interface OsBrandIconProps {
  os: SetupOsKey | string
  size?: number | string
  className?: string
}

export function OsBrandIcon({ os, size = 15, className }: OsBrandIconProps) {
  const px = typeof size === 'number' ? `${size}px` : size
  const normalized = os.trim().toLowerCase()

  if (normalized === 'windows' || normalized === 'win') {
    return (
      <svg
        xmlns='http://www.w3.org/2000/svg'
        viewBox='0 0 24 24'
        fill='currentColor'
        aria-hidden='true'
        style={{ width: px, height: px }}
        className={cn('shrink-0 text-sky-600 dark:text-sky-400', className)}
      >
        <path d='M3 12V6.75l6-1.32v6.48L3 12zm17-9v8.75l-10 .15V5.21L20 3zM3 13l6 .09v6.81l-6-1.15V13zm7 .25l10 .15V21l-10-1.91v-5.84z' />
      </svg>
    )
  }

  return (
    <svg
      xmlns='http://www.w3.org/2000/svg'
      viewBox='0 0 24 24'
      fill='currentColor'
      aria-hidden='true'
      style={{ width: px, height: px }}
      className={cn('shrink-0 text-foreground', className)}
    >
      <path d='M18.71 19.5c-.83 1.24-1.71 2.45-3.05 2.47-1.34.03-1.77-.79-3.29-.79-1.53 0-2 .77-3.27.82-1.31.05-2.3-1.32-3.14-2.53C4.25 17 2.94 12.45 4.7 9.39c.87-1.52 2.43-2.48 4.12-2.51 1.28-.02 2.5.87 3.29.87.78 0 2.26-1.07 3.81-.91.65.03 2.47.26 3.64 1.98-.09.06-2.17 1.28-2.15 3.81.03 3.02 2.65 4.03 2.68 4.04-.03.07-.42 1.44-1.38 2.83M13 3.5c.73-.83 1.94-1.46 2.94-1.5.13 1.17-.34 2.35-1.04 3.19-.69.85-1.83 1.51-2.95 1.42-.15-1.15.41-2.35 1.05-3.11z' />
    </svg>
  )
}
