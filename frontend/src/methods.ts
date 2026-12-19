// Short display names for the segmentation methods.
const SHORT_TITLES: Record<string, string> = {
  cellpose: 'Cellpose-SAM',
  stardist: 'StarDist',
  'classical-watershed': 'Classical watershed',
}
export const methodTitle = (m: { name: string; title: string }) => SHORT_TITLES[m.name] ?? m.title

