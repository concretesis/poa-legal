# ADR 0003: Camada raw imutável, endereçada por hash

**Status:** aceito

## Contexto
Os parsers de PDF vão precisar de correções frequentes. O site pode mudar ou tirar documentos do ar.

## Decisão
Guardar todo arquivo baixado sem alteração, com nome igual ao SHA-256 do conteúdo, e separar ingestão de extração. Cada parser tem uma versão; o manifesto registra qual versão processou cada arquivo.

## Consequências
- Corrigir um parser = incrementar a versão e reprocessar, sem tocar no site.
- Arquivos idênticos nunca são duplicados.
- Cada linha do warehouse pode ser rastreada até o documento original.
- Custo de armazenamento cresce, mas PDFs de ata são pequenos e o R2 free cobre com folga.
