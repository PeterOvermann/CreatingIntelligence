# Second-order networks

A second-order binary associative network, viewed from the perspective of topological memory. Here, every input
element, rather than every pair of input elements, addresses a memory set. 

Enhancing classical Willshaw nets, this implementation adopts the retrieval
algorithm of topological memory, in particular the kWTA selection with cutoff,
and iterative refinement.

See also: https://creatingintelligence.org/#appendix-second-order-networks

## Files

`memory2_python.py`: Memory implementation, using the same interface as `memory_python.py`

`run.py`: Memory test script

`testing-baseline.txt`: Output of the memory test