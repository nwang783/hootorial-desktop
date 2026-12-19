import { mount } from 'svelte'
import 'katex/dist/katex.min.css'
import './theme.css'
import App from './App.svelte'

import FloatingPad from './board/FloatingPad.svelte'

const floating = (window as Window & {__HOOT_PAD__?:boolean}).__HOOT_PAD__
mount(floating ? FloatingPad : App, { target: document.getElementById('app')! })
