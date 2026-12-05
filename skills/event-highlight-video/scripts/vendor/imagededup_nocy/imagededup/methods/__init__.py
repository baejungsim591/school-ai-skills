from .hashing import PHash, AHash, DHash, WHash
def __getattr__(name):  # 로컬 수정: CNN(torch·torchvision)은 쓸 때만 import
    if name == 'CNN':
        from .cnn import CNN
        return CNN
    raise AttributeError(name)
