# Los Álamos del Huilo

React y Vite. Con las dependencias instaladas ejecuta `npm run dev` y abre la dirección que indique Vite. En una copia nueva instala primero con `pnpm install --frozen-lockfile` o `npm install`.

- `npm run build` genera dist con las cuatro páginas prerenderizadas.
- `npm run preview` sirve la última compilación localmente.
- `npm test` compila y comprueba rutas, recursos, contactos y tarifas.

El código se encuentra en src, las fotografías y letreros en public/assets. Usa el servidor de desarrollo para ver los cambios. La carpeta dist se regenera en cada compilación.

## Vercel

Importa la carpeta del proyecto como raíz. vercel.json configura Vite, npm run build y dist. No hacen falta variables de entorno. Las rutas /, /hostal/, /cabanas/ y /camping/ disponen de HTML propio con el contenido inicial. React activa las galerías al cargar la página.

## Contenido

Las descripciones, contactos y tarifas provienen de la información entregada por el cliente. La historia y las fotos provienen del material gráfico. Las imágenes de camping muestran el entorno.

En src/contenido.json cada fila de tarifas contiene el grupo, el valor en temporada baja y el valor en temporada alta, en pesos chilenos. src/components/Tarifas.jsx genera el resumen y las fichas. Al cambiar precios, cotejar también los valores de referencia de sitio.test.js. Las fechas de temporada informadas corresponden exclusivamente al camping.

Facebook figura por nombre hasta contar con la URL oficial. El formulario de cabañas abre un mensaje para el bot en src/reserva.js. El visitante debe enviarlo desde WhatsApp y esperar la confirmación de la encargada.

## Transiciones

src/animaciones.js usa GSAP 3.13.0 desde jsDelivr. La portada da 0,8 segundos a cada entrada y deja 0,5 segundos entre frases. Si la biblioteca tarda más de 450 ms desde el montaje, la entrada usa Web Animations. Las transiciones respetan la preferencia de movimiento reducido. El texto alternativo ampliable del letrero está en src/contenido.json.
