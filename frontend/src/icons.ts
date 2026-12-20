/** 24 格线条图标，文字继续承担操作名称。 */
const paths = {
  refresh: "M20 10a8 8 0 1 0-1 6M20 4v6h-6",
  swap: "M3 7h17m-5-5 5 5-5 5M21 17H4m5-5-5 5 5 5",
  records: "M5 3h13a1 1 0 0 1 1 1v16H6a3 3 0 0 1-3-3V5a2 2 0 0 1 2-2Zm-2 14a3 3 0 0 1 3-3h13M8 7h7m-7 3h4",
  import: "M12 15V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5",
  board: "M3 3h18v18H3zM9 3v18m6-18v18M3 9h18M3 15h18M9 7a2 2 0 1 1 0 4 2 2 0 1 1 0-4",
  users: "M9 4a4 4 0 1 1 0 8 4 4 0 1 1 0-8M2 21v-2a6 5 0 0 1 6-5h2a6 5 0 0 1 6 5v2M16 4a4 4 0 0 1 0 8m2 3q4 1 4 6",
  hint: "M8 16c0-4-3-3-3-8a7 6 0 1 1 14 0c0 5-3 4-3 8ZM9 19h6m-5 3h4",
  territory: "M3 4h18v16H3ZM3 14h6V9h5v4h7M6 7h1m9 10h2",
  undo: "M9 4 3 10l6 6M3 10h10q8 0 8 8v2",
  back: "M15 5 8 12l7 7", next: "M9 5l7 7-7 7", first: "M5 5v14M17 5l-7 7 7 7",
  last: "M19 5v14M7 5l7 7-7 7", play: "M6 4v16l13-8z", pause: "M8 4v16M16 4v16",
  home: "M3 10 12 3l9 7v11h-7v-7h-4v7H3z", more: "M5 9l7 7 7-7",
  close: "M5 5l14 14M5 19 19 5",
};
export function icon(name: keyof typeof paths) {
  return `<svg class="line-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}

/** 首页的局部棋形由落点绘制，在容器内裁切，不响应点击。 */
export function coverBoard(): string {
  const stones = [[1,3],[2,3],[3,2],[4,1],[3,5],[4,4],[5,5],[5,6],[6,4],[7,3],[7,6],[8,5],[2,6],[9,2]];
  return `<svg aria-hidden="true" class="cover-board" viewBox="0 0 560 400">
    <defs>
      <linearGradient id="maple" x2="80%" y2="90%"><stop stop-color="#ffe1a2"/><stop offset="1" stop-color="#c98844"/></linearGradient>
      <radialGradient id="obsidian" cx="30%" cy="23%" r="78%"><stop stop-color="#585a59"/><stop offset=".48" stop-color="#272727"/><stop offset="1" stop-color="#101113"/></radialGradient>
      <radialGradient id="ivory" cx="35%" cy="24%" r="79%"><stop stop-color="#fff"/><stop offset=".65" stop-color="#f6f2e9"/><stop offset="1" stop-color="#c4bdae"/></radialGradient>
      <pattern id="mesh" width="50" height="50" patternUnits="userSpaceOnUse"><path d="M0 0h50M0 0v50" stroke="#553217" stroke-width="2"/></pattern>
    </defs>
    <rect x="12" y="-50" width="630" height="560" rx="14" fill="url(#maple)"/>
    ${Array.from({length:90},(_,i)=>`<path d="M${20+i*6} -50q${5+i%11} 215 0 580" fill="none" stroke="#703c1a" opacity=".${i%4+2}5" stroke-width=".32"/>`).join("")}
    <rect x="50" y="-50" width="550" height="520" fill="url(#mesh)"/>
    <circle cx="200" cy="100" r="4" fill="#37230f"/><circle cx="500" cy="100" r="4" fill="#37230f"/>
    ${stones.map(([x,y],i)=>`<g transform="translate(${x*50} ${y*50})"><circle fill="#361b1280" cy="4" r="24"/>
      <circle fill="url(#${i%2 ? "ivory" : "obsidian"})" r="23.8"/>${i===8?'<circle r="7" fill="none" stroke="#f0c379" stroke-width="2.4"/>':""}</g>`).join("")}</svg>`;
}
