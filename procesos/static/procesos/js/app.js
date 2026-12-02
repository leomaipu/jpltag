/*
  jpltag — mejoras progresivas. Todo funciona sin este archivo (formularios
  normales, menús <details>); acá solo se agrega comodidad. Vive en un
  archivo propio porque la CSP del servidor no admite scripts dentro del
  HTML (script-src 'self').
*/
(function () {
  "use strict";
  var doc = document;
  doc.documentElement.classList.add("js");

  function tamano(bytes) {
    if (bytes < 1024 * 1024) { return Math.max(1, Math.round(bytes / 1024)) + " KB"; }
    return (bytes / (1024 * 1024)).toFixed(1).replace(".", ",") + " MB";
  }

  function mostrarArchivo(input) {
    var zona = input.closest(".soltar");
    if (!zona) { return; }
    var nombre = zona.querySelector(".soltar__nombre");
    var titulo = zona.querySelector(".soltar__titulo");
    if (input.files && input.files.length) {
      var f = input.files[0];
      nombre.textContent = f.name + " (" + tamano(f.size) + ")";
      nombre.hidden = false;
      if (titulo) { titulo.textContent = "Archivo listo. Toca para cambiarlo"; }
    } else {
      nombre.hidden = true;
      if (titulo) { titulo.textContent = titulo.getAttribute("data-inicial"); }
    }
  }

  // Si el formulario vuelve con errores, el foco va al resumen para que se lea.
  var errores = doc.querySelector("[data-enfocar]");
  if (errores) { errores.focus({ preventScroll: false }); }

  // El selector de juzgado envía el formulario al cambiar.
  doc.addEventListener("change", function (e) {
    var t = e.target;
    if (t.matches("[data-autoenviar]") && t.form) { t.form.submit(); }
    if (t.matches("input[type=file]")) { mostrarArchivo(t); }
  });

  // Arrastrar y soltar sobre la zona del Excel.
  ["dragenter", "dragover"].forEach(function (nombre) {
    doc.addEventListener(nombre, function (e) {
      var zona = e.target.closest && e.target.closest(".soltar");
      if (zona) { e.preventDefault(); zona.classList.add("arrastrando"); }
    });
  });
  ["dragleave", "drop"].forEach(function (nombre) {
    doc.addEventListener(nombre, function (e) {
      var zona = e.target.closest && e.target.closest(".soltar");
      if (zona) { zona.classList.remove("arrastrando"); }
    });
  });

  // La fecha de sentencia se muestra solo con «Sentencia». El CSS lo hace con
  // :has(); esta clase cubre los navegadores que no lo tienen (Firefox < 121).
  function marcarSentencia(form) {
    var elegido = form.querySelector('.tarjetas-tipo input:checked');
    form.classList.toggle("es-sentencia", !!elegido && elegido.value === "SENTENCIA");
  }
  doc.querySelectorAll("form[data-procesa]").forEach(marcarSentencia);
  doc.addEventListener("change", function (e) {
    var form = e.target.closest("form[data-procesa]");
    if (form && e.target.closest(".tarjetas-tipo")) { marcarSentencia(form); }
  });

  // Acciones que no se deshacen (cancelar una generación): piden confirmación.
  doc.addEventListener("submit", function (e) {
    var form = e.target;
    if (form.matches("[data-confirmar]") && !window.confirm(form.getAttribute("data-confirmar"))) {
      e.preventDefault();
    }
  });

  // Revisar la nómina toma unos segundos: se muestra el estado de espera en
  // vez de dejar una pantalla quieta.
  doc.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form.matches("[data-procesa]") || !form.checkValidity()) { return; }
    window.setTimeout(function () {
      // Un segundo clic enviaría la misma nómina dos veces.
      form.querySelectorAll('button[type="submit"]').forEach(function (b) { b.disabled = true; });
      form.classList.add("enviando");
      var aviso = form.querySelector(".procesando");
      if (aviso) { aviso.focus(); window.scrollTo({ top: 0 }); }
    }, 0);
  });

  // Mantenedor de bloques: botones − / + y vista en vivo de los cupos.
  (function () {
    var vista = doc.querySelector("[data-vista-cupos]");
    var total = doc.getElementById("id_cupos_totales");
    if (!vista || !total) { return; }
    var usadosCampo = doc.getElementById("id_cupos_usados");
    var medidor = vista.querySelector("meter");
    var tUsados = vista.querySelector("[data-vista-usados]");
    var tTotal = vista.querySelector("[data-vista-total]");
    var original = parseInt(vista.getAttribute("data-usados"), 10) || 0;

    function entero(campo, defecto) {
      var n = parseInt(campo && campo.value, 10);
      return isNaN(n) ? defecto : n;
    }
    function pintar() {
      var t = Math.max(entero(total, 1), 1);
      var u = usadosCampo && usadosCampo.value !== "" ? entero(usadosCampo, original) : original;
      if (medidor) {
        medidor.max = t;
        medidor.low = Math.floor(t * 0.7);
        medidor.high = Math.floor(t * 0.95);
        medidor.value = Math.min(u, t);
      }
      if (tUsados) { tUsados.textContent = u; }
      if (tTotal) { tTotal.textContent = t; }
    }
    doc.querySelectorAll("[data-paso]").forEach(function (b) {
      b.hidden = false;
      b.addEventListener("click", function () {
        var minimo = parseInt(total.min, 10) || 1;
        var maximo = parseInt(total.max, 10) || 500;
        var nuevo = entero(total, minimo) + parseInt(b.getAttribute("data-paso"), 10);
        total.value = Math.min(Math.max(nuevo, minimo), maximo);
        pintar();
      });
    });
    total.addEventListener("input", pintar);
    if (usadosCampo) { usadosCampo.addEventListener("input", pintar); }
  })();

  // Serie de horarios: cuántos bloques saldrían, antes de crearlos.
  (function () {
    var form = doc.querySelector("[data-serie]");
    if (!form) { return; }
    var salida = form.querySelector("[data-serie-resumen]");
    var anuncio = form.querySelector("[data-serie-anuncio]");
    var MAXIMO = 48;
    function minutos(texto) {
      var m = /^(\d{1,2}):(\d{2})/.exec(texto || "");
      return m ? parseInt(m[1], 10) * 60 + parseInt(m[2], 10) : null;
    }
    function hhmm(n) {
      return ("0" + Math.floor(n / 60)).slice(-2) + ":" + ("0" + (n % 60)).slice(-2);
    }
    function resumir() {
      var d = minutos(form.elements.desde.value);
      var h = minutos(form.elements.hasta.value);
      var c = parseInt(form.elements.cada.value, 10);
      var texto = "", problema = false;
      if (d === null || h === null || isNaN(c) || c < 5) {
        texto = "";
      } else if (h < d) {
        texto = "La última audiencia no puede ser antes que la primera.";
        problema = true;
      } else {
        var n = Math.floor((h - d) / c) + 1;
        if (n > MAXIMO) {
          texto = "Así saldrían " + n + " bloques; el máximo por vez es " + MAXIMO + ". Sube el intervalo o acorta el rango.";
          problema = true;
        } else {
          var horas = [];
          for (var m = d; m <= h; m += c) { horas.push(hhmm(m)); }
          var lista = horas.length > 4
            ? horas.slice(0, 3).join(", ") + " … " + horas[horas.length - 1]
            : horas.join(", ");
          texto = horas.length + (horas.length === 1 ? " bloque: " : " bloques: ") + lista + ".";
        }
      }
      salida.textContent = texto;
      salida.classList.toggle("serie__resumen--error", problema);
      return texto;
    }
    form.addEventListener("input", resumir);
    // Al lector de pantalla se le avisa al terminar de editar un campo, no en cada tecla.
    form.addEventListener("change", function () { if (anuncio) { anuncio.textContent = resumir() || ""; } });
    resumir();
  })();

  // Tras guardar un bloque la página salta a su fila: el aviso queda a la
  // vista un momento aunque el bloque esté más abajo, y se retira solo.
  (function () {
    var avisos = doc.querySelector(".mensajes");
    var ancla = window.location.hash ? window.location.hash.slice(1) : "";
    // getElementById y no :target: al cargar el script, el navegador aún no lo resolvió.
    if (!avisos || !ancla || !doc.getElementById(decodeURIComponent(ancla))) { return; }
    if (avisos.querySelector(".error, .warning")) { return; }   // los errores no se retiran
    avisos.classList.add("mensajes--ancla");
    window.setTimeout(function () {
      avisos.classList.add("mensajes--saliendo");
      window.setTimeout(function () { avisos.classList.add("mensajes--retirado"); }, 450);
    }, 6000);
  })();

  // UTM: el gráfico se lee con el dedo o el mouse. Sin JavaScript queda el valor
  // de cada mes en su título y en la tabla.
  doc.querySelectorAll("[data-utm-serie]").forEach(function (figura) {
    var svg = figura.querySelector("svg");
    var zonas = figura.querySelectorAll(".utm-escalera__zona");
    var lectura = figura.querySelector("[data-utm-lectura]");
    var resumen = figura.querySelector("[data-utm-resumen]");
    var punto = figura.querySelector("[data-utm-punto]");
    var guia = figura.querySelector("[data-utm-guia]");
    var inicial = punto.getAttribute("d");
    var espera = null;

    function volver() {
      punto.setAttribute("d", inicial);
      guia.setAttribute("hidden", "");
      lectura.hidden = true;
      resumen.hidden = false;
    }

    // Se busca el mes más cercano al puntero: con el dedo, el navegador deja de
    // avisar qué elemento hay debajo una vez que empieza el arrastre.
    function seguir(e) {
      window.clearTimeout(espera);
      var caja = svg.getBoundingClientRect();
      var x = (e.clientX - caja.left) * svg.viewBox.baseVal.width / caja.width;
      var cerca = zonas[0];
      zonas.forEach(function (z) {
        if (Math.abs(z.getAttribute("data-x") - x) < Math.abs(cerca.getAttribute("data-x") - x)) { cerca = z; }
      });
      var centro = cerca.getAttribute("data-x");
      punto.setAttribute("d", "M" + centro + " " + cerca.getAttribute("data-y") + "h0.01");
      guia.setAttribute("x1", centro);
      guia.setAttribute("x2", centro);
      guia.removeAttribute("hidden");
      lectura.textContent = cerca.getAttribute("data-texto");
      lectura.hidden = false;
      resumen.hidden = true;
    }

    svg.addEventListener("pointerdown", seguir);
    svg.addEventListener("pointermove", seguir);
    // Con el mouse vuelve al salir; con el dedo, un momento después de soltar.
    svg.addEventListener("pointerleave", function (e) {
      if (e.pointerType === "mouse") { volver(); return; }
      espera = window.setTimeout(volver, 3000);
    });
  });

  // El botón dice dónde se va a guardar, y no se confirma sobre nada.
  doc.querySelectorAll("[data-utm-confirma]").forEach(function (form) {
    var boton = form.querySelector("[data-utm-boton]");
    var marcas = form.querySelectorAll('input[name="juzgados"]');
    var valor = form.getAttribute("data-pesos");
    function pintar() {
      var n = form.querySelectorAll('input[name="juzgados"]:checked').length;
      boton.disabled = n === 0;
      boton.textContent = n === 0 ? "Marca un juzgado"
        : marcas.length === 1 ? "Confirmar " + valor
        : "Confirmar " + valor + " en " + n + (n === 1 ? " juzgado" : " juzgados");
    }
    form.addEventListener("change", pintar);
    pintar();
  });

  // «Generar cartas»: muestra solo lo que aplica a lo elegido, una vista
  // previa de las fechas escritas y el repaso de cómo saldrán las cartas.
  // Todo con textContent: nada de lo que escribe la persona se interpreta
  // como HTML. Lo que vale es lo que valida el servidor; esto solo ayuda.
  (function () {
    var form = doc.querySelector("form[data-generar]");
    if (!form) { return; }
    var el = form.elements;
    var vista = form.querySelector("[data-vista-fechas]");
    var repaso = form.querySelector("[data-repaso]");
    var DIA = new Intl.DateTimeFormat("es-CL", { weekday: "short", day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
    var NUM = new Intl.NumberFormat("es-CL");
    var HORA = "(\\d{1,2}[:.]\\d{2})\\s*(?:hrs?\\.?|horas|h)?";
    // Igual que motor/audiencias.py: entre la fecha y la hora, espacio o coma.
    var SEP = "(?:\\s*,\\s*|\\s+)(?:a\\s+las\\s+)?";
    var LINEA = new RegExp("^\\s*(?:(\\d+)\\s*(?:-|–|—|a|hasta)\\s*(\\d+)\\s*[:=]?\\s*)?(\\d{1,2}/\\d{1,2}/\\d{4})(?:" + SEP + HORA + ")?\\s*$", "i");
    var FECHA_HORA = new RegExp("^\\s*(\\d{1,2}/\\d{1,2}/\\d{4})(?:" + SEP + HORA + ")?\\s*$", "i");
    var ENTRE_FECHAS = /\s*,\s*(?=\d{1,2}\/\d{1,2}\/\d{4})/;

    function marcado(nombre) {
      var r = form.querySelector('input[name="' + nombre + '"]:checked');
      return r ? r.value : "";
    }
    function marcar(nombre, valor) {
      var r = form.querySelector('input[name="' + nombre + '"][value="' + valor + '"]');
      if (r) { r.checked = true; }
    }
    function etiqueta(nombre) {
      var r = form.querySelector('input[name="' + nombre + '"]:checked');
      var l = r && r.closest("label");
      var t = l && l.querySelector(".opcion__titulo, .segmento__titulo");
      return t ? t.textContent.trim() : "";
    }
    function fecha(texto) {
      var p = texto.split("/");
      var d = parseInt(p[0], 10), m = parseInt(p[1], 10), a = parseInt(p[2], 10);
      var f = new Date(Date.UTC(a, m - 1, d));
      return f.getUTCDate() === d && f.getUTCMonth() === m - 1 ? f : null;
    }
    function hora(texto) {
      if (!texto) { return ""; }
      var p = texto.split(/[:.]/);
      var h = parseInt(p[0], 10), m = parseInt(p[1], 10);
      return h > 23 || m > 59 ? null : ("0" + h).slice(-2) + ":" + ("0" + m).slice(-2);
    }

    // Una fila por línea escrita: {col, fecha, hora} o {col, error}.
    function leerFechas() {
      var cantidad = marcado("reparto") === "CANTIDAD";
      var porFecha = parseInt(el.cartas_por_fecha && el.cartas_por_fecha.value, 10);
      var filas = [], vistos = {}, rangos = [], n = 0, desdeCarta = 1;
      var lineas = [];
      (el.fechas_audiencia.value || "").replace(/[\u200b\u200c\u200d\u2060\ufeff]/g, "").split("\n").forEach(function (linea, i) {
        (cantidad ? linea.split(ENTRE_FECHAS) : [linea]).forEach(function (t) { lineas.push([i + 1, t]); });
      });
      lineas.forEach(function (par) {
        var linea = par[1];
        if (!linea.trim()) { return; }
        n += 1;
        var m = (cantidad ? FECHA_HORA : LINEA).exec(linea);
        var fila = { linea: par[0] };
        if (!m) {
          fila.error = "«" + linea.trim() + "» no se entiende";
          filas.push(fila);
          return;
        }
        var f = fecha(cantidad ? m[1] : m[3]);
        var h = hora(cantidad ? m[2] : m[4]);
        if (!f) { fila.error = "la fecha no existe"; }
        else if (h === null) { fila.error = "la hora no es válida (00:00 a 23:59)"; }
        fila.fecha = f;
        fila.hora = h;
        if (cantidad) {
          var clave = (f ? f.getTime() : m[1]) + " " + h;
          if (!fila.error && vistos[clave]) { fila.error = "fecha repetida"; }
          vistos[clave] = true;
          fila.col = porFecha > 0
            ? "Cartas " + NUM.format(desdeCarta) + "–" + NUM.format(desdeCarta + porFecha - 1)
            : "Fecha " + n;
          if (porFecha > 0) { desdeCarta += porFecha; }
        } else if (m[1]) {
          var d = parseInt(m[1], 10), hs = parseInt(m[2], 10);
          fila.col = NUM.format(d) + " – " + NUM.format(hs);
          if (!fila.error && d > hs) { fila.error = "el folio inicial es mayor que el final"; }
          rangos.push([d, hs, fila]);
        } else {
          fila.col = "Toda la nómina";
          fila.global = true;
        }
        filas.push(fila);
      });
      if (!cantidad) {
        rangos.sort(function (a, b) { return a[0] - b[0]; });
        for (var k = 1; k < rangos.length; k += 1) {
          if (rangos[k][0] <= rangos[k - 1][1] && !rangos[k][2].error) { rangos[k][2].error = "se solapa con otro bloque"; }
        }
        if (filas.length > 1 && filas.some(function (f) { return f.global; })) {
          filas.forEach(function (f) { if (f.global && !f.error) { f.error = "una fecha sola va sin otras líneas"; } });
        }
      }
      return { filas: filas, cantidad: cantidad, porFecha: porFecha };
    }

    function pintarVista(lectura) {
      if (!vista) { return; }
      var cuerpo = vista.querySelector("[data-vista-filas]");
      var titulo = vista.querySelector("[data-vista-titulo]");
      vista.querySelector("[data-vista-col]").textContent = lectura.cantidad ? "Cartas" : "Folios";
      while (cuerpo.firstChild) { cuerpo.removeChild(cuerpo.firstChild); }
      vista.hidden = lectura.filas.length === 0;
      var errores = 0, conHora = 0, dias = [];
      lectura.filas.forEach(function (f) {
        var tr = doc.createElement("tr");
        var c1 = doc.createElement("td"), c2 = doc.createElement("td"), c3 = doc.createElement("td");
        if (f.error) {
          errores += 1;
          tr.className = "con-error";
          c1.textContent = "Línea " + f.linea;
          c2.textContent = f.error;
          c2.colSpan = 2;
          tr.appendChild(c1); tr.appendChild(c2);
        } else {
          c1.textContent = f.col;
          c2.textContent = DIA.format(f.fecha).replace(/\./g, "");
          c3.textContent = f.hora ? f.hora + " hrs." : "sin hora";
          if (!f.hora) { c3.className = "sin-hora"; } else { conHora += 1; }
          dias.push(f.fecha.getTime());
          tr.appendChild(c1); tr.appendChild(c2); tr.appendChild(c3);
        }
        cuerpo.appendChild(tr);
      });
      var n = lectura.filas.length;
      if (errores) {
        titulo.textContent = errores === 1 ? "Hay 1 línea por corregir" : "Hay " + errores + " líneas por corregir";
      } else if (n) {
        var desde = Math.min.apply(null, dias), hasta = Math.max.apply(null, dias);
        var rango = desde === hasta ? "el " + DIA.format(new Date(desde)) : "del " + DIA.format(new Date(desde)) + " al " + DIA.format(new Date(hasta));
        titulo.textContent = (lectura.cantidad ? n + (n === 1 ? " fecha" : " fechas") : (n === 1 && lectura.filas[0].global ? "Una fecha para toda la nómina" : n + (n === 1 ? " bloque de folios" : " bloques de folios")))
          + ", " + rango.replace(/\./g, "") + (conHora === n ? ", con hora" : conHora ? ", algunas con hora" : ", sin hora");
      }
      titulo.classList.toggle("vista-fechas__titulo--error", errores > 0);
    }

    function siguienteReg(reg) {
      var m = /^(.*?)(\d+)$/.exec(reg);
      if (!m) { return null; }
      var numero = (parseInt(m[2], 10) + 1).toString();
      while (numero.length < m[2].length) { numero = "0" + numero; }
      return m[1] + numero;
    }

    function poner(item, estado, texto) {
      var fila = repaso.querySelector('[data-repaso-item="' + item + '"]');
      fila.setAttribute("data-estado", estado);
      fila.querySelector("[data-repaso-valor]").textContent = texto;
      return estado === "ok";
    }

    function pintarRepaso(lectura) {
      if (!repaso) { return; }
      var listos = 0;
      var archivo = el.nomina && el.nomina.files && el.nomina.files[0];
      var guardada = el.nomina_guardada && el.nomina_guardada.value;
      listos += poner("nomina", archivo || guardada ? "ok" : "falta",
        archivo ? archivo.name : guardada ? "La que ya subiste" : "Falta elegir el Excel");
      var tipo = marcado("tipo_carta");
      listos += poner("tipo", tipo ? "ok" : "falta", etiqueta("tipo_carta") || "Elige el tipo");
      var aud;
      if (tipo === "SENTENCIA") {
        var fs = el.fecha_audiencia.value;
        aud = fs ? ["ok", "Sentencia del " + fs.split("-").reverse().join("/")] : ["falta", "Falta la fecha de la sentencia"];
      } else if (marcado("origen_audiencia") === "AGENDA") {
        var cupos = parseInt(form.querySelector(".panel-agenda").getAttribute("data-cupos"), 10) || 0;
        aud = cupos ? ["ok", "Agenda: " + NUM.format(cupos) + (cupos === 1 ? " cupo libre" : " cupos libres")] : ["error", "La agenda no tiene cupos libres"];
      } else {
        var malas = lectura.filas.filter(function (f) { return f.error; }).length;
        var buenas = lectura.filas.length - malas;
        if (!lectura.filas.length) { aud = ["falta", "Faltan las fechas de audiencia"]; }
        else if (malas) { aud = ["error", malas === 1 ? "1 línea por corregir" : malas + " líneas por corregir"]; }
        else if (lectura.cantidad && !(lectura.porFecha > 0)) { aud = ["falta", buenas + (buenas === 1 ? " fecha" : " fechas") + "; falta «Cartas por fecha»"]; }
        else if (lectura.cantidad) { aud = ["ok", buenas + (buenas === 1 ? " fecha" : " fechas") + ", " + NUM.format(lectura.porFecha) + " cartas cada una"]; }
        else { aud = ["ok", lectura.filas[0].global ? "Una fecha para toda la nómina" : buenas + (buenas === 1 ? " bloque por folios" : " bloques por folios")]; }
      }
      listos += poner("audiencia", aud[0], aud[1]);
      var reg = (el.reg.value || "").trim();
      var r2 = reg && siguienteReg(reg);
      listos += poner("reg", r2 ? "ok" : reg ? "error" : "falta",
        r2 ? reg + ", " + r2 + ", " + siguienteReg(r2) + "…" : reg ? "Debe terminar en un número" : "Falta el de la primera carta");
      var nombre = (el.nombre_firmante.value || "").trim();
      var cargo = el.cargo_firma.value ? el.cargo_firma.options[el.cargo_firma.selectedIndex].text : "";
      listos += poner("firma", nombre && cargo ? "ok" : "falta",
        nombre && cargo ? nombre + " · " + cargo : nombre ? nombre + " · falta el cargo" : "Falta quién firma");
      repaso.querySelector("[data-repaso-avance]").textContent =
        listos === 5 ? "Todo listo para generar." : listos + " de 5 listos";
    }

    function actualizar() {
      form.classList.toggle("es-agenda", marcado("origen_audiencia") === "AGENDA");
      form.classList.toggle("es-cantidad", marcado("reparto") === "CANTIDAD");
      var lectura = leerFechas();
      pintarVista(lectura);
      pintarRepaso(lectura);
    }

    // Sin elección previa: como decide el servidor.
    if (!marcado("origen_audiencia")) { marcar("origen_audiencia", "FECHAS"); }
    if (!marcado("reparto")) { marcar("reparto", el.cartas_por_fecha && el.cartas_por_fecha.value ? "CANTIDAD" : "FOLIOS"); }
    if (repaso) { repaso.hidden = false; }
    form.addEventListener("input", actualizar);
    form.addEventListener("change", actualizar);
    actualizar();
  })();

  // Si la persona vuelve con "Atrás", el navegador puede restaurar la página
  // con el estado de espera encendido: se apaga.
  window.addEventListener("pageshow", function (e) {
    if (e.persisted) {
      doc.querySelectorAll("form.enviando").forEach(function (f) { f.classList.remove("enviando"); });
    }
  });

  // El menú de usuario se cierra al tocar fuera o con Escape.
  doc.addEventListener("click", function (e) {
    doc.querySelectorAll("details.menu[open]").forEach(function (m) {
      if (!m.contains(e.target)) { m.removeAttribute("open"); }
    });
  });
  doc.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") { return; }
    doc.querySelectorAll("details.menu[open]").forEach(function (m) {
      m.removeAttribute("open");
      var s = m.querySelector("summary");
      if (s) { s.focus(); }
    });
  });
})();
