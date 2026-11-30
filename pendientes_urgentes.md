# Pendientes urgentes (actualizada el 2026-10-26)

Lo que falta para que el libro esté listo. Se trabaja en el tomo II; el tomo I no se toca por ahora ("aún no decido nada").

## Aviso desde LabSim: 8 pacientes nuevos de latencia media y tardía (2026-11-25)

Para el OSCE de Electrofisiología (4-dic) se crearon en LabSim ocho pacientes de práctica con la vía central alterada. Hasta ahora solo Juan Raúl (cap. 30) y Alba Campos (cap. 28) tenían corticales alterados. **No son del libro**: están en la práctica libre de LabSim, en la carpeta "Latencias media y tardía (práctica, fuera del libro)" (casos 167 a 174 de producción). Se armaron con el editor real (escenarios centrales de `CaseProfile::CENTRAL_SCENARIOS`), cada uno con anamnesis para el chat.

| Caso | Paciente | Edad | Cuadro periférico | Lo central |
|---|---|---|---|---|
| 167 | Jorge Cruz | 63 | presbiacusia leve | ACV temporal izquierdo: Na-Pa baja en C3 (efecto electrodo) |
| 168 | Laura Contreras | 56 | normal | ACV temporoparietal derecho: Na-Pa baja en C4 |
| 169 | Ángel Vega | 5 | disfunción tubaria leve (OME recurrente, tubos) | privación: P1 tardía (~250 ms) |
| 170 | Irene Mendoza | 8 | GJB2 moderada, audífonos desde los 5 | privación: P1 tardía (~200 ms) |
| 171 | Mónica García | 74 | presbiacusia leve | deterioro cognitivo: P300 ~415 ms y pequeña |
| 172 | Ángel Rodríguez | 67 | presbiacusia leve | deterioro cognitivo: P300 ~445 ms |
| 173 | Ignacio Salazar | 9 | normal | TPAC: MMN muy reducida, Na-Pa algo baja en C3 |
| 174 | Blanca Vega | 12 | normal | TPAC: MMN reducida, P300 algo tardía |

Cubren varios huecos de la sección "Para el libro, desde las clases de Electro" (más abajo): efecto electrodo en el MLR, P1 tardía y P300 lenta. **Falta decidir dónde van.** Él sugiere que quizás no entren como casos del libro, sino que se mencionen para practicar (por ejemplo en H14 o en el cap. 30: "practica en LabSim con…"). Mientras no estén en el catálogo del libro, no aparecen al entrar sin cuenta: hoy se practican solo con cuenta. Los pedidos (cuadro, edad, central, anamnesis) están en LabSim, `scripts/practica_lmt/`.

## Aviso desde LabSim: inhibición residual del H06 (2026-11-13)

Al docente le informaron que la inhibición residual se hace así, y LabSim ya la evalúa de esta forma (técnica T03): en el **mismo oído del acúfeno**, con un tono o ruido **una octava abajo** de su frecuencia. Se le dice al paciente *"Escuche mi pitido. Avíseme cuando solo escuche el mío y no el suyo"* y se sube hasta que contesta *"Ahora solo escucho el suyo"*. Desde ese nivel se suben **15 dB** y se deja sonar un minuto; después siguen las dos preguntas (al apagar y al minuto). El NME sigue siendo una medida aparte.

El H06 (paso 5 de la acufenometría, el párrafo del LDL y el recuadro "Lo que dicen las normas") todavía dice "una octava por encima o por debajo" y "10 dB sobre el NME". Decidir si el libro se cambia. Detalle en LabSim, `docs/decisiones.md`.

## Exámenes previos de los pacientes en LabSim: revisar (2026-10-29)

En la práctica libre de LabSim, la ficha de cada paciente del libro trae la hoja de los exámenes previos: los que el libro muestra y el capítulo no enseña (el paciente del cap. 11 viene al PEATC con su audiometría hecha) y los que cuenta su historia clínica ("{{-138}} Audiometría de base…": esa línea lleva su hoja). Se dibujan con este mismo motor de figuras. Tabla completa en LabSim, `scripts/libro/historia_examenes.json`; resumen en LabSim `docs/audiometria_previa.md`.

1. **Estados anteriores, provisorios: revisar y regenerar.** Seis exámenes cuentan un estado distinto al de hoy y no hay figura del libro para ellos. Se pidieron con su cuadro y su edad en `material/casos/previo_*.json`, pero `armar_casos.sh` no corrió: podman no arranca en este kernel ("overlay is not supported over extfs") y el disco está al 99 %. Por eso `generados/previo_*.json` lleva, por ahora, los datos de otro caso ya generado con el mismo cuadro y sexo (campo `_reusado_de`):
   - Cap. 8, ototóxica (8.1), base de -138 días y control de -116: de cap31_meseta (normal, hombre de 33; él tenía 31). Audiometría y emisiones.
   - Cap. 19, sobre lo real, ingreso de -2200: de cap33_control (muesca de 4 kHz, 41; él tenía 46).
   - Cap. 33, control, ingreso de -2920 y control de -2555: de cap33_base (normal, 33).
   - Cap. 33, reposo, control en terreno de -14 (TTS): de cap33_control (muesca, 41; él tenía 29). Es un TTS: decidir si la muesca de un trauma crónico sirve.
   - Cap. 34, hidrops, audiometría de -1100: de cap24_gentamicina (normal, 52; él tenía 51).
   - Paciente 37 (cap. 6), ocupacional de -2900: de cap31_buena (normal, 41; él tenía 39).
   Al volver podman: `material/figuras/armar_casos.sh 'previo_*'` y, en LabSim, `scripts/libro/previos.py --solo-historia`.
2. **Sin hoja todavía:** cap. 7 autoinmune, -70 días ("SN moderada OD, OI normal": no hay caso con un oído autoinmune y el otro sano); cap. 10 GJB2, PEATC de -1065 (umbral de V 70 dB) y refuerzo visual de -365 (60-65 dB, que no calza con la severa de hoy); cap. 34 exagera, ingreso de -2200 (la audiometría real, sin la exageración de hoy); H8 unilateral, refuerzo visual en campo libre de -730.
3. **Tamizajes:** 23 líneas ("AABR refiere OD y OI", "tamizaje escolar: no pasa") llevan una tarjeta con el resultado de cada oído, sin curva. Revisar dos inferencias: cap. 16 efusión, -18 ("refiere en el oído derecho": se puso OI pasa), y cap. 1 estenosis/atresia, -2900 (OD "no evaluable").

## Tomo II (caps. 1 a 38)

0. **Otoscopías del lado contrario (revisión de colegas, 2026-11-27): hecho en el tomo II.** 98 fotos reflejadas (`Reflejada: sí` en `otoscopias/CREDITOS-casos.md` y en las tablas de los caps. 2 a 4; regeneradas con `armar_otoscopias.py`). Falta rearmar el tomo II para verlo. **Tomo I, sin tocar:** 10 fotos de las H usan la misma foto y el mismo lado que pacientes reflejados (`h3_p33_od`, `h9_p33_od`, `h12_p33_od`, `h24_p33_od`, `h3_p37_od`, `h24_p37_od`, `h2_p42_od`, `h3_p42_od`, `h4_p42_od`, `h12_p42_od`): cuando se retome el tomo I basta `python3 herramientas/armar_otoscopias.py h` (ya saben de qué oído es su foto, por `otoscopias/AJUSTES.json`), para que el paciente se vea igual en los dos tomos. **Ojo:** `armar_otoscopias.py` sin argumentos regenera también las del tomo I. **Página para revisar el oído de cada foto, girarla y ajustarla: `python3 herramientas/revisar_otoscopias.py` → http://127.0.0.1:8765** (guarda en `AJUSTES.json`, actualiza la columna Reflejada y regenera las fotos del tomo II); las 93 fotos del banco que señalaron los revisores están como «sin confirmar». Quedan del tema "Otoscopia: falta o mejorar" del consolidado (oídos sin foto, fotos poco nítidas, la duda de Jocelyn con el OD del caso 24.3).

1. **Otoscopía de tres casos con efusión, sin decidir (2026-10-21: "ese es otro problema, luego").** Todos los pacientes de los caps. 1 a 34 llevan otoscopía (foto y descripción, `otoscopias/CREDITOS-casos.md` y `otoscopias/DESCRIPCIONES.md`), salvo estos tres, cuyo texto no dice qué se ve: cap16_efusion (20 días, OD refiere, timpanograma plano), cap17_efusion_neonatal (12 semanas, bilateral) y cap30_nino_otitis (7 años, "tímpanos opacos" hace 60 días, curva C bilateral). Falta decidir la descripción y si llevan foto de efusión del banco. Además, los autores revisan el lado de cada foto en `investigacion/otoscopias_revision/` (columna "Reflejada" + `herramientas/armar_otoscopias.py`).

## Para el libro, desde las clases de Electro (2026-10-26)

0. **H13 y H14 no tienen casos con registro: LabSim sí los modela.** `material/ilustraciones/hacer_cap17_assr.py` dice "LabSim no genera ASSR" y simula a mano; `ESTADO.md` anota H13 "sin LabSim". Pero `src/abr/assr.py` (`Recording`, búsqueda automática, grilla con p, espectro, nHL → eHL) y `src/abr/cortical.py` (MLR C3/Cz/C4, CAEP, P300, MMN, con el bloque `Central`: hemisferio, oído, estado, tensión cervical, retardo de P1 y P300, error de conteo) generan todo eso desde los casos. Hallazgos al armar los decks:
   - **ASSR**: el único caso con figura es Alba (17.3), dibujado a mano. Con el motor salen la grilla y el audiograma estimado de Pedro (17.2), Andrea (17.1), Jorge (17.4; el ASSR "detecta" 60-80 nHL con ABR plano: es el caso que enseña por qué no se hace), Enrique (19.2) y Marta Sofía (19.3). Para Alba el motor da umbrales de 100 a 120 nHL (sobre el tope de la BSA) si se deja subir: sirve como advertencia. La corrección del motor es 15/12/10/10 (criterio de trabajo), no la de la BSA: decidir cuál usa el libro.
   - **MLR**: solo Juan (30.1) tiene MLR, y es simétrico. No hay ningún caso con efecto electrodo ni efecto oído, ni con el reflejo postauricular dibujado (H14 lo describe), ni dormido. Con `Central` se generan: ACV con C4 reducido con los dos oídos, schwannoma (Lourdes, 11.2) con el OD mínimo en todos los canales (y la advertencia de descontar la periferia), Natalia (30.3) dormida vs despierta, Sara (30.2) con PAM (mastoides vs lóbulo). Candidatos a casos de H14 o del cap. 30.
   - **Corticales**: falta un caso de P1 en implante coclear (período sensible de Sharma) y uno de P300 lenta con tarea mal hecha; generados sobre cap19_nina (edad 6 → 7, `p1_retardo_ms` 130 → 85) y h10_anciano (`p300_retardo_ms` 70, `conteo_error` 0,3).
   - Scripts, JSON y el cómo en `trabajo/investigacion/electro_2026-10-26/LEEME.md`.

## Tomo I (caps. B y H y anexos), en espera

-3. **Revisión de la versión digital (él, 2026-10-27; `ediciones/digital/libro-tomo-I.pdf` del 27-oct 21:34). Todo hecho el mismo día y probado por capítulo en `salida/`; falta rearmar el tomo I (y el KDP) para verlo junto:**
   - Pág. 6 (créditos) se pasaba a la 7: `padding-top` de `.creditos` de 105 a 85 mm (KDP sigue en 60 mm; allí ya cabía).
   - B1.15: los globos al lado de cada recuadro, no encima.
   - B3.6, B3.7 y B3.11 traducidas (`material/ilustraciones/traducir_b3_openstax.py`; originales en `*-en.jpg`).
   - H1.4: dos otoscopías normales, A = OD (Viscaino n14) y B = OI (Viscaino n11), con `material/otoscopias/armar_h01_normal.py`.
   - H3.1 y H3.6 a todo el ancho (`:::figura … completa`, nuevo; `:::imagen … completa`).
   - H3.2.1 (caso): sigue en la columna, ahora a todo su ancho.
   - H4.1.1 y H4.1.2 unidas (audiograma combinado); H4.1.3 más grande (logo compacta).
   - **Regla: el tomo I usa los tamaños del tomo II** (`reglas_maquetacion_tomo2.md`, sección 3): figuras del motor en la columna a todo su ancho; audiogramas de los casos desde H4 unidos (H4, H5, H6, H8, H12, H24); logo y emisiones compactas en las H; fuera de la columna, el audiograma unido, el campo libre y la logo a media página.
   - H8.1 (sala de VRA vista desde arriba) dibujada: `material/ilustraciones/hacer_h08_sala_vra.py` → `h08-sala-vra.svg`.
   - **Otoscopías en los casos del tomo I** (regla del tomo II: todo paciente con la foto y la descripción de cada oído, aunque sea normal). Los pacientes de práctica llevan las mismas del tomo II; los casos por cuadro, fotos normales nuevas de KPJ. Filas en `material/otoscopias/CREDITOS-casos.md` (sección "Tomo I") y `DESCRIPCIONES.md`; fotos con `herramientas/armar_otoscopias.py h`. **Faltan:** la foto retraída del OD de h7_retraccion (la eligen los autores, como en el cap. 2; por ahora va la descripción sola), h7_lactante (efusión neonatal, sin decidir como cap17_efusion_neonatal) y que los autores revisen el lado de las fotos nuevas.
   - **Audiómetro de LabSim con el estilo nuevo (2026-10-28):** cuatro capturas propias, cada una armada para su capítulo, con los globos reubicados: H3 (tono y enmascarante), H5 (Habla y SN; antes no estaba en Habla), H8 (campo libre: *C. libre* sigue en gris en LabSim, el texto lo dice) y H24 (vigilancia). `material/ilustraciones/hacer_capturas_audiometro.py` (usa el script de capturas de LabSim sin tocarlo). Todas a todo el ancho. **Faltan** las otras capturas de LabSim, copiadas el 2026-10-19 y quizá con el estilo viejo: impedanciómetro (H7), emisiones (H9), ABR y AABR (H10; el ABR cambió de colores el 27-oct), ECochG (H11) y VEMP (H12).
   - **Texto perdido en el PDF (arreglado 2026-10-28):** el tomo I del 28-oct 11:10 salió sin H3 desde "Conoce tu equipo" hasta "Los símbolos": WeasyPrint perdía el texto que seguía a una figura a todo el ancho (column-span) dentro de las dos columnas. En el tomo I esas figuras ahora cierran el bloque de columnas, como las fichas. Verificado: los 37 capítulos del tomo I con todos sus títulos.
   - Visto al revisar, sin tocar: H7 deja media página en blanco en los casos H7.2 a H7.4 (ya pasaba antes: la ficha no se separa de su figura).

-2. **Errores de procedimiento y conocimiento (2026-10-22):** 15 agentes leyeron todo el tomo I. 4 graves (H30 l.411 CVF bajo el LIN; B01 l.242 reclutamiento por "líquido"; H12 tabla Li 2015 con oVEMP por golpe; H04/H05 AI del habla 45 vs 40, decide el autor), ~100 imprecisos, ~45 discutibles. **Los 4 graves corregidos el 2026-10-22** (también el cap. 5, que usaba la regla de 45 dB); falta rearmar H4, H5, H12, H30, B1 y el cap. 5. Imprecisos verificados (54 confirmados, 32 parciales, 19 falsos) y 82 aplicados el mismo día; abiertos en CONSOLIDADO.md ("Aplicación"); el del margen de +10 dB se resolvió al volver al protocolo (los márgenes quedan como observación de Yacullo). Falta rearmar. Todo commiteado (8dc66cc). **Regla nueva (él, 2026-10-22): si el protocolo ORL 2019 lo indica, va el protocolo; los demás autores como observación, y nunca se dice en el libro que el protocolo esté mal.** Ya vueltos al protocolo: enmascaramiento del habla (H4, H5, cap. 5), márgenes de Katz (observación), LDL, SRT 1 de 2, inicio del reflejo 80 dB, instrucción de H3, supine roll 30 s, tubo 1,5 cm (H22), "efecto rebote" (H26), contraindicaciones del vHIT (`auditoria_protocolo.md`). Las decisiones que quedan están en el Excel (`protocolo_vs_libro.xlsx`, hoja "Decide tú"). Ver `investigacion/errores_tomo1_2026-10-22/CONSOLIDADO.md`.

-1. **Estilo del tomo II en el tomo I (2026-10-22):** activado por defecto (letra, texto corrido, leyendas, créditos al final, paginador). H3 convertido (casos con hoja auditiva y prosa en vez de globos; respaldo `investigacion/prueba_paginas/*.antes`). Los créditos de las imágenes del tomo I van al índice del final del tomo II (`armado_incremental.py`, `_solo_creditos`; suma ~1 min al armado del II); el tomo I no lleva índice propio. **Un solo índice de créditos, al final del tomo II (decidido por él, 2026-10-22).** Los pies de las imágenes del tomo I ya declaran su crédito ("Imagen propia del libro.", "Imagen propia: captura de LabSim.", o "Imagen: ilustración generada con inteligencia artificial."); falta ponerlo a las 4 que aún no existen. Faltan las figuras de los casos del resto de las H (hoja auditiva, impedanciometría, motor al 80 %), regenerarlas compactas con LabSim y rearmar `libro-tomo-I.pdf` (el último, 22-oct 00:57, es de antes del estilo). Los 90 `verificar` que quedan: informes en `investigacion/verificar_tomo1_2026-10-22/`.


1. **236 `<!-- verificar -->`** en los capítulos B y H (280 en todo el libro, 2026-10-21): citas sin texto completo leído, cifras de fuentes secundarias, normas sin DOI. Resolver uno por uno.
3. **Capítulos sin escribir:** B2 fisiología (la colega) y B3 histología (fuera por ahora). Varios capítulos ya remiten a B2 y B3.
4. **Apéndices A-E** del índice sin hacer (van en el tomo I, por volumen; 2026-10-21). Los caps. 9, 11, 12, 14 y 17 del tomo II remiten al A: tablas normativas del ABR y la ECochG (los caps. 9, 11, 12, 14 y 17 remiten al A), clasificaciones, tasas de tamizaje, glosario, créditos de imágenes.
5. **Ilustraciones que no existen** (salen como recuadro con la descripción): el tomo I ya no tiene ninguna. `h03-alta-frecuencia`, `h04-grafico-meseta` y `h09-sonda` se hicieron el 2026-10-30 como SVG propios (`hacer_h03_fundamento.py`, `hacer_h04_esquemas.py`, `hacer_h09.py`), con valores ilustrativos; falta que las revisen los autores. Siguen con IA en el tomo I: `h01-traccion`, `h01-otoscopio`, `h01-lavado`, `h02-tecnica`, `h03-cabina-fonos` y `h03-vibrador-mastoides` (`h08-sala-vra` hecha el 2026-10-27, `hacer_h08_sala_vra.py`; al 2026-10-21 ya existen `cap06-electromotilidad`, `04-formas-reflejo` y `cap10-potasio`). H12 ya tiene las vías del VEMP (captura de labyrinthus3d). Revisar si labyrinthus3d o los otros simuladores también sirven para `cap09-hidrops` y `cap10-potasio`. Las ilustraciones de Gemini del 2026-10-15 que el autor dio por "llenas de errores" siguen en el libro. Imagenología (TC/RM/Rx): 29 imágenes insertadas el 2026-10-17 (tandas A y B, ver ESTADO.md).
6. **Fotos propias de los equipos nasales** (decisión del autor). El LDL de H3 y las restricciones de H19 pasaron al Excel (2026-10-22).
7. **Pendientes anteriores al loop:** pasada de "fundamento fisiológico" en H1, H2, H4, H5, H7, H8, H9 y H10; índice de Hood para citarlo en los capítulos de ABR; práctica offline de los pacientes del libro.
8. **H5, SRT: "palabras familiares" está mal (él, 2026-10-30).** H5 § 2 dice "dictando **dos palabras familiares** en cada nivel"; el protocolo ORL 2019 dice **dos palabras compuestas** por nivel, y manda el protocolo. Corregir al rearmar el tomo I (el capítulo no se tocó). Las listas de compuestas no estaban en ninguna parte: LabSim armó una provisoria de 25 (`ListWords.PALABRAS` y `MITADES`, "Compuestas (SRT)"; el paciente repite la palabra entera, media o nada), a validar por él.

Además: la revisión de fondo del texto como material docente (clínica correcta, tono del autor) todavía no la hace nadie del equipo.
9. **Aviso desde LabSim (2026-11-05): las figuras de ABR y corticales del motor salen planas.** Desde el 2026-10-28 el ABR de LabSim registra con lo que está puesto en la pestaña Electrodos, y desde el 2026-11-05 también con los fonos de inserción: sin electrodos ni fonos, la curva sale plana (con los rótulos I-III-V encima de una línea recta). `motor/abr.py::_ventana` y `motor/cortical.py::_ventana` abren `AbrMainWindow` sin ponerlos. Arreglo: después de `w.la_super(...)`, llamar `w.montaje.de_libro(2)` y `w._con_montaje()` (es el montaje de rutina: piel preparada, Cz-mastoides-Fpz y los fonos enrollados cada uno en su oído). Las hojas que trae el paciente en LabSim (`scripts/libro/previos.py`) ya lo hacen por su cuenta; las figuras del libro hechas desde el 28-10 hay que rehacerlas.

## Aviso desde LabSim (2026-11-16): anamnesis de sueño en los casos del cap. 38

Para el práctico de polisomnografía se completó en la base de LabSim
(`cases.data.Anamnesis.otros` de las fichas 159-162) lo que el alumno pregunta
en la anamnesis de sueño y no estaba: corazón, talla y peso, alcohol, tabaco y
drogas, orina nocturna y remedios para dormir (suspendidos por indicación de
la secretaria). Si se quiere igual en el libro, copiarlo a
`material/casos/generados/cap38_{roncador,moderado,grave,dudosa}.json` desde
la base (no se tocó el libro).

## Aviso desde LabSim (2026-11-27): H2, el Rinne va primero

La autora del capítulo enseña **Rinne primero y después Weber**, como el
protocolo ORL 2019 (él, 2026-11-27). H2 hoy dice "Weber primero" (BSA 2022,
§ "1. Weber primero" y el Rinne desde el oído al que fue el Weber):
corresponde cerrar `trabajo/notas/incongruencias_protocolo.md` #8 como
"revertir" y dejar la BSA en "Lo que dicen las normas". LabSim ya exige el
Rinne primero en el indicador de diapasones (`AcumetriaTecnica`, T07). No se
tocó el capítulo.
