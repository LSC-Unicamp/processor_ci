# ProcessorCI

O ProcessorCI recebe a URL de um núcleo e coordena as versões revisadas de
Discover, Wrapper, Tests, Perf, Controller e Communication por submódulos Git.
O fluxo principal usa o pacote `processorci/`; os antigos scripts locais de
FPGA e Jenkins foram removidos.
Discover seleciona os arquivos de fonte e valida a compilação inicial;
Wrapper qualifica o candidato gerado para a fonte e configuração exatas.
Veja a [arquitetura](docs/architecture.md) e a
[integração Discover–Wrapper](docs/guides/discover-wrapper-handoff.md).

## Instalação

```bash
git clone --recurse-submodules https://github.com/LSC-Unicamp/processor_ci.git
cd processor_ci
python -m pip install -e .
```

Se o repositório já foi clonado, inicialize os submódulos com
`git submodule update --init --recursive`.

## Uso

```bash
python -m processorci.cli add https://github.com/OWNER/CORE.git
python -m processorci.cli --help
```

`--branch` seleciona o ramo acompanhado e `--top` escolhe um módulo de topo.
Sem `--top`, Discover seleciona um topo e registra as outras possibilidades.
Use `--state-root DIRETORIO` em todos os comandos quando os resultados
ficarem fora do diretório padrão `.processorci-state`.

Os comandos `status`, `inspect-run`, `unresolved`, `plan-work`, `evidence` e
`compare` consultam execuções salvas. `reconcile`, `queue`, `plan-queue`,
`run-queue` e `recover-queue` acompanham atualizações do núcleo. A
[documentação](docs/README.md) contém o roteiro, os limites atuais e as
evidências retidas.

[English](README.md)
