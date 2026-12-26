set -e
cd ~
[ -d UxPlay ] || git clone --depth 1 https://github.com/FDH2/UxPlay UxPlay
cd UxPlay; git log -1 --format='%H %cd'; 
mkdir -p build; cd build
cmake -G Ninja .. 
ninja
ls -la uxplay.exe
echo BUILD_OK
