# Source this file in Bash from any directory.
_epoc_sdk_dir=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
export EPOCROOT=$_epoc_sdk_dir/epoc_cpp_sdk
export PATH="$_epoc_sdk_dir/gcc-3.0-psion-98r2-9/bin:$EPOCROOT/epoc32/tools:$PATH"
export TMP=$EPOCROOT/tmp
unset _epoc_sdk_dir
