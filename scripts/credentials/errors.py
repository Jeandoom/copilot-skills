"""凭证管理自定义异常。"""


class CredentialError(Exception):
    """凭证相关异常基类。"""


class CredentialNotFound(CredentialError):
    """指定的凭证字段不存在。"""


class CredentialsMissing(CredentialError):
    """必需字段缺失。"""


class CredentialsFileError(CredentialError):
    """凭证文件读写错误。"""
