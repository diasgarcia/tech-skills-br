// O jsdom não implementa <dialog> nem alguns métodos de layout/rolagem usados em testes.
const dialogProto = HTMLDialogElement?.prototype;
if (dialogProto && typeof dialogProto.show !== 'function') {
  Object.defineProperty(dialogProto, 'show', {
    configurable: true,
    value(this: HTMLDialogElement) {
      if (this.open) {
        throw new DOMException('O diálogo já está aberto', 'InvalidStateError');
      }
      this.setAttribute('open', '');
    },
  });
  Object.defineProperty(dialogProto, 'showModal', {
    configurable: true,
    value(this: HTMLDialogElement) {
      if (this.open) {
        throw new DOMException('O diálogo já está aberto', 'InvalidStateError');
      }
      this.setAttribute('open', '');
    },
  });
  Object.defineProperty(dialogProto, 'close', {
    configurable: true,
    value(this: HTMLDialogElement, returnValue?: string) {
      if (!this.open) return;
      this.removeAttribute('open');
      if (returnValue !== undefined) this.returnValue = returnValue;
      this.dispatchEvent(new Event('close'));
    },
  });
}

if (typeof Element !== 'undefined' && typeof Element.prototype.scrollIntoView !== 'function') {
  Element.prototype.scrollIntoView = () => undefined;
}

if (typeof window !== 'undefined') {
  window.scrollTo = () => undefined;
  if (typeof window.ResizeObserver !== 'function') {
    class ResizeObserverStub {
      observe = () => undefined;
      unobserve = () => undefined;
      disconnect = () => undefined;
    }
    window.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver;
  }
}
