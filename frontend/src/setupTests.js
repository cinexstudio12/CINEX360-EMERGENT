// jsdom in CRA's Jest lacks TextEncoder, which react-router needs
import { TextDecoder, TextEncoder } from "util";

Object.assign(global, { TextEncoder, TextDecoder });

// Pages scroll to the top on load; jsdom doesn't implement it
window.scrollTo = () => {};
