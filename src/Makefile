.PHONY: codegen clean reset-out

ifeq ($(OS),Windows_NT)
    JUPYTER_TRANSPORT_FLAGS := --KernelManager.transport_encryption=auto
else
    UNAME_S := $(shell uname -s)
    ifeq ($(UNAME_S),Linux)
        JUPYTER_TRANSPORT_FLAGS := --KernelManager.transport=ipc
    else ifeq ($(UNAME_S),Darwin)
        JUPYTER_TRANSPORT_FLAGS := --KernelManager.transport=ipc
    else
        JUPYTER_TRANSPORT_FLAGS := --KernelManager.transport_encryption=auto
    endif
endif

codegen:
	jupyter nbconvert --to notebook --execute --inplace $(JUPYTER_TRANSPORT_FLAGS) sym.ipynb
	jupyter nbconvert --to notebook --execute --inplace $(JUPYTER_TRANSPORT_FLAGS) advect.ipynb

clean:
	git -C .. clean -fdX -- out/
	rm -rf build/

# destructive: discard local edits to tracked files in out/
reset-out:
	git -C .. checkout -- out/
