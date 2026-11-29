declare module "plotly.js-basic-dist-min" {
  const plotly: {
    newPlot(element: HTMLElement, traces: object[], layout: object, config: object): Promise<unknown>;
    restyle(element: HTMLElement, update: object, indices: number[]): Promise<unknown>;
    relayout(element: HTMLElement, update: object): Promise<unknown>;
    purge(element: HTMLElement): void;
  };
  export default plotly;
}
