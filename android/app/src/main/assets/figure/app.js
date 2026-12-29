// Her figure inside the app: FigureShow.kt calls window.figure.show, .wear, .act, .strike, .glance, .level and .attempt, and is told here when
// she's ready and what she can do, or why she can't be shown.

const tell = (message) => window.lenaFigure?.postMessage(JSON.stringify(message));
const why = (error) => String(error?.message ?? error).slice(0, 200);

(async () => {
  try {
    // Imported in here, so the app also hears of a web view too old to read the engine.
    const { Figure } = await import('./figure.js');
    const figure = new Figure(document.getElementById('figure'), { onLost: () => tell({ lost: true }) });
    await figure.load('/model/lena.glb', new URLSearchParams(location.search).get('wears')); // what she wears, if that's a file of its own
    window.figure = figure;
    tell({ ready: true, ...figure.abilities() });
  } catch (error) {
    tell({ failed: why(error) });
  }
})();
