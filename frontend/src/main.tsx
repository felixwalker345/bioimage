import '@mantine/core/styles.css'
import './app.css'
import { MantineProvider, createTheme, type MantineColorsTuple } from '@mantine/core'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'

// Accent: the blue of a Hoechst / DAPI nuclear stain, the images this app is built for.
const hoechst: MantineColorsTuple = [
  '#eef3ff', '#dce4ff', '#b5c7ff', '#8aa7ff', '#6c91ff', '#5b8cff', '#4373ff', '#2f62e6', '#2654c8', '#1c45a8',
]

const theme = createTheme({
  primaryColor: 'hoechst',
  primaryShade: { light: 7, dark: 5 },
  colors: { hoechst },
  fontFamily: '-apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", system-ui, Roboto, sans-serif',
  fontFamilyMonospace: 'ui-monospace, "SF Mono", Menlo, Consolas, monospace',
  defaultRadius: 6,
  fontSizes: { xs: '11px', sm: '13px', md: '14px', lg: '16px', xl: '20px' },
  headings: { fontWeight: '600', sizes: { h4: { fontSize: '15px' }, h5: { fontSize: '14px' }, h6: { fontSize: '13px' } } },
  components: {
    Tooltip: { defaultProps: { openDelay: 400, withArrow: true, events: { hover: true, focus: true, touch: false } } },
    Popover: { defaultProps: { radius: 10, shadow: 'lg' } },
    Menu: { defaultProps: { radius: 10, shadow: 'lg' } },
    Modal: { defaultProps: { radius: 12 } },
  },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MantineProvider theme={theme} defaultColorScheme="auto">
      <App />
    </MantineProvider>
  </StrictMode>,
)
