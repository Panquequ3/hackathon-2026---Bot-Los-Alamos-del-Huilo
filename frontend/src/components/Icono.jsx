const iconos = {
  telefono: "M8 3H5a2 2 0 0 0-2 2c0 13 11 24 24 24a2 2 0 0 0 2-2v-5l-8-3-3 3a22 22 0 0 1-8-8l3-3-3-8Z",
  correo: "M3 6h26v20H3zM3 7l13 10L29 7",
  cabanas: "M2 13 16 2l14 11M6 11v16h20V11M13 27V16h6v11M22 7V3h4v7M6 15h4m-4 4h4m12-4h4m-4 4h4",
  hostal: "M3 27V6m0 17h26v4M3 18h26v5M6 15v-4h6v4zM15 18V9h9q5 0 5 5v4",
  camping: "M3 27 19 3m10 24L13 3M2 27h28M11 27l5-10 5 10",
  departamento: "M3 29h26M7 29V3h18v26M13 29v-7h6v7M12 9h2m4 0h2m-8 6h2m4 0h2",
  personas: "M16 10a5 5 0 1 1-10 0 5 5 0 1 1 10 0M2 27v-2a9 7 0 0 1 18 0v2M21 5a5 5 0 0 1 0 10m3 4q6 1 6 8",
  baja: "M4 22q0-17 24-19 0 25-20 24M3 30l17-17",
  alta: "M23 16a7 7 0 1 1-14 0 7 7 0 1 1 14 0M16 2v4m0 20v4M2 16h4m20 0h4M6 6l3 3m14 14 3 3M6 26l3-3M23 9l3-3",
  superficie: "M4 4h24v24H4zM10 22 22 10m-7 0h7v7m-12-2v7h7",
}

export default function Icono({ id }) {
  return <svg aria-hidden="true" viewBox="0 0 32 32" width="32" height="32" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d={iconos[id]} /></svg>
}
